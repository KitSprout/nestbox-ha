"""Tests of taking over the entities the app wrote, under their ids."""

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_START
from homeassistant.core import CoreState, HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.const import DOMAIN, ID_PREFIX
from custom_components.nestbox.entity import NestboxEntity
from custom_components.nestbox.sensor import NestboxHostSensor
from custom_components.nestbox.takeover import async_prepare

from .common import (
    SLUG,
    account_entry,
    app_of,
    app_writes,
    folders,
    load_payload,
    make_entry,
    of_account,
    post,
    shown,
    start,
)

STATUS = "sensor.nestbox_status"
FOLDER = "sensor.nestbox_folder_"


@contextmanager
def at_the_last_moment(act: Callable[[HomeAssistant, str], Any]) -> Iterator[None]:
    """Do something with the id an entity asks for right before it is added."""

    def prepare(hass: HomeAssistant, entity: NestboxEntity) -> None:
        async_prepare(hass, entity)
        act(hass, entity.asked_id)

    with patch("custom_components.nestbox.hub.async_prepare", prepare):
        yield


def app_was_faster(hass: HomeAssistant, entity_id: str) -> None:
    """Write a state where the integration has just made room."""
    hass.states.async_set(entity_id, "from_app")


def check_taken_over(hass: HomeAssistant, payload: dict[str, Any]) -> None:
    """Every id the app lists is an entity's now, and nothing stands beside them."""
    registry = er.async_get(hass)
    for ref in payload["entities"]:
        entity_id = ref["entity_id"]
        assert shown(hass)[entity_id] != "from_app", entity_id
        entry = registry.async_get(entity_id)
        assert entry, entity_id
        assert entry.platform == DOMAIN
    assert not [entity_id for entity_id in shown(hass) if entity_id.endswith("_2")]


async def disable_and_enable(
    hass: HomeAssistant, client: Any, entry: MockConfigEntry, payload: dict[str, Any]
) -> None:
    """Let the app write its entities while the integration is disabled."""
    await hass.config_entries.async_set_disabled_by(
        entry.entry_id, ConfigEntryDisabler.USER
    )
    await hass.async_block_till_done()
    assert await post(client, payload) == 404
    await app_writes(client, payload)
    await hass.config_entries.async_set_disabled_by(entry.entry_id, None)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED


async def test_first_takeover_keeps_ids(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The states the app wrote become entities of the same ids."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    await app_writes(client, payload)
    assert await post(client, payload) == 200
    check_taken_over(hass, payload)

    payload["status"]["host"]["summary"] = "online"
    assert await post(client, payload) == 200
    assert shown(hass)[STATUS] == "online"


async def test_takeover_after_disable_enable(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The ids are registered already, and the app wrote states under them."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    assert await post(client, payload) == 200
    await disable_and_enable(hass, client, config_entry, payload)
    assert shown(hass)[STATUS] == "from_app"
    assert await post(client, payload) == 200
    check_taken_over(hass, payload)


async def test_takeover_after_failed_load(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app wrote its states while the entry could not load."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    assert await post(client, payload) == 200
    with patch("custom_components.nestbox.NestboxHub", side_effect=ConfigEntryNotReady):
        await hass.config_entries.async_reload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    await app_writes(client, payload)
    await hass.config_entries.async_reload(config_entry.entry_id)
    assert await post(client, payload) == 200
    check_taken_over(hass, payload)


@pytest.mark.parametrize("app_first", [False, True])
async def test_takeover_after_restart(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    app_first: bool,
) -> None:
    """Home Assistant shows the registered entities as unavailable until they are back."""
    hass.set_state(CoreState.not_running)
    config_entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        f"{SLUG}_status",
        config_entry=config_entry,
        suggested_object_id="nestbox_status",
    )
    client = await start(hass, hass_client)
    hass.bus.async_fire(EVENT_HOMEASSISTANT_START)
    await hass.async_block_till_done()
    hass.set_state(CoreState.running)
    assert shown(hass) == {STATUS: "unavailable"}
    payload = load_payload()
    if app_first:
        await app_writes(client, payload)
    assert await post(client, payload) == 200
    check_taken_over(hass, payload)


async def test_answers_503_when_an_id_is_refused(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A state in the way costs one round, for a known id and for a new one."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload("payload_not_set_up")
    await app_writes(client, payload)
    with at_the_last_moment(app_was_faster):
        assert await post(client, payload) == 503
    assert await post(client, payload) == 200
    assert shown(hass) == {STATUS: "not_set_up"}

    await disable_and_enable(hass, client, config_entry, payload)
    with at_the_last_moment(app_was_faster):
        assert await post(client, payload) == 503
    assert await post(client, payload) == 200
    assert shown(hass) == {STATUS: "not_set_up"}


@pytest.mark.no_fail_on_log_exception
async def test_entity_that_fails_at_the_last_step(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An entity Home Assistant drops while it writes the first state is refused."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload("payload_not_set_up")
    with patch.object(NestboxHostSensor, "available", property(lambda _: 1 / 0)):
        assert await post(client, payload) == 503
    assert await post(client, payload) == 200
    assert shown(hass) == {STATUS: "not_set_up"}


async def test_id_taken_in_between(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An id another entity got first is given up, or the app would wait for ever."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload("payload_not_set_up")
    with at_the_last_moment(
        lambda hass, entity_id: er.async_get(hass).async_get_or_create(
            "sensor", "other", "1", suggested_object_id="nestbox_status"
        )
    ):
        assert await post(client, payload) == 200
    assert shown(hass) == {f"{STATUS}_2": "not_set_up"}


async def test_renamed_entity_stays_renamed(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The user's id counts, and nothing is left under the old one."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    assert await post(client, payload) == 200
    er.async_get(hass).async_update_entity(STATUS, new_entity_id="sensor.my_box")
    await hass.async_block_till_done()
    assert shown(hass)["sensor.my_box"] == "needs_action"

    payload["status"]["host"]["summary"] = "online"
    assert await post(client, payload) == 200
    assert shown(hass)["sensor.my_box"] == "online"
    assert STATUS not in shown(hass)

    await hass.config_entries.async_reload(config_entry.entry_id)
    await app_writes(client, payload)
    assert await post(client, payload) == 200
    assert shown(hass)["sensor.my_box"] == "online"
    assert STATUS not in shown(hass)


async def test_renamed_entity_of_an_entry_added_again(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Home Assistant remembers the user's id of an entry that was removed."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload("payload_not_set_up")
    assert await post(client, payload) == 200
    er.async_get(hass).async_update_entity(STATUS, new_entity_id="sensor.my_box")
    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    await app_writes(client, payload)

    again = make_entry()
    again.add_to_hass(hass)
    assert await hass.config_entries.async_setup(again.entry_id)
    assert await post(client, payload) == 200
    assert shown(hass) == {"sensor.my_box": "not_set_up"}


async def test_user_disabled_entity_answers_200(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An entity the user does not want is no refusal."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    assert await post(client, payload) == 200
    er.async_get(hass).async_update_entity(
        STATUS, disabled_by=er.RegistryEntryDisabler.USER
    )
    await hass.async_block_till_done()
    assert await post(client, payload) == 200
    assert STATUS not in shown(hass)

    await hass.config_entries.async_reload(config_entry.entry_id)
    await app_writes(client, payload)
    assert await post(client, payload) == 200
    assert await post(client, payload) == 200
    assert STATUS not in shown(hass)
    assert len(shown(hass)) > 10


async def test_two_posts_at_once(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Two requests share the entities the first one makes."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    await app_writes(client, payload)
    assert await asyncio.gather(post(client, payload), post(client, payload)) == [
        200,
        200,
    ]
    check_taken_over(hass, payload)


async def test_two_folders_with_one_slug(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Folders are told apart by their names, whatever ids the app makes of them."""
    client = await start(hass, hass_client, config_entry)
    payload = folders(("foo", "foo"), ("Foo", "foo_2"))
    await app_writes(client, payload)
    assert await post(client, payload) == 200
    registry = er.async_get(hass)

    def ids() -> dict[str, str | None]:
        return {
            name: registry.async_get_entity_id(
                "sensor", DOMAIN, f"{SLUG}_folder_{name}"
            )
            for name in ("foo", "Foo")
        }

    assert ids() == {"foo": f"{FOLDER}foo", "Foo": f"{FOLDER}foo_2"}

    # Removed: the app now lists the other one under the free id; its entity stays.
    registry.async_remove(f"{FOLDER}foo")
    await hass.async_block_till_done()
    assert await post(client, folders(("Foo", "foo"))) == 200
    assert ids() == {"foo": None, "Foo": f"{FOLDER}foo_2"}
    assert shown(hass)[f"{FOLDER}foo_2"] == "online"

    # Added again: the id the app lists for it is the other one's.
    payload = folders(("Foo", "foo"), ("foo", "foo_2"))
    for _ in range(2):
        assert await post(client, payload) == 200
    assert ids() == {"foo": f"{FOLDER}foo", "Foo": f"{FOLDER}foo_2"}


async def test_very_long_folder_name(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An id longer than Home Assistant takes is cut, at the first round."""
    client = await start(hass, hass_client, config_entry)
    payload = folders(("a" * 250, "a" * 250))
    for _ in range(2):
        assert await post(client, payload) == 200
    entity_id = f"{FOLDER}{'a' * 250}"[:255]
    assert shown(hass)[entity_id] == "online"


async def test_id_of_a_helper(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An entity of the user's keeps its id; the new sensor gets another, said once."""
    assert await async_setup_component(
        hass,
        "template",
        {
            "template": [
                {
                    "sensor": [
                        {"name": "Nestbox sessions working", "state": "3"},
                        {"name": "Nestbox run", "unique_id": "mine", "state": "4"},
                    ]
                }
            ]
        },
    )
    await hass.async_block_till_done()
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    for _ in range(3):
        assert await post(client, payload) == 200
    assert shown(hass)["sensor.nestbox_sessions_working"] == "3"
    assert shown(hass)["sensor.nestbox_sessions_working_2"] == "2"
    assert shown(hass)["sensor.nestbox_run"] == "4"
    assert shown(hass)["sensor.nestbox_run_2"] == "running"
    assert caplog.text.count("Nestbox uses sensor.nestbox_sessions_working_2") == 1


async def test_second_app_gets_ids_of_its_own(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Both apps list the same ids; the second one's come from its device's name."""
    client = await start(
        hass,
        hass_client,
        config_entry,
        make_entry("local_nestbox", "Nestbox (dev)"),
    )
    payload = load_payload("payload_no_status")
    second = payload | {"app": app_of("local_nestbox")}
    for _ in range(2):
        assert await post(client, payload) == 200
        assert await post(client, second) == 200
    assert shown(hass) == {
        "sensor.nestbox_status": "not_running",
        "sensor.nestbox_run": "idle",
        "sensor.nestbox_dev_status": "not_running",
        "sensor.nestbox_dev_run": "idle",
    }


async def test_removing_the_entry_clears_its_states(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app can write its entities again under the same ids, and lose them again."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    assert await post(client, payload) == 200
    await hass.config_entries.async_remove(config_entry.entry_id)
    await hass.async_block_till_done()
    assert not shown(hass)
    assert await post(client, payload) == 404
    await app_writes(client, payload)

    again = make_entry()
    again.add_to_hass(hass)
    assert await hass.config_entries.async_setup(again.entry_id)
    assert await post(client, payload) == 200
    check_taken_over(hass, payload)


async def test_app_of_an_account_has_ids_of_its_account(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Beside the first app, an account's app takes over its own ids, with its name."""
    user = account_entry("user")
    client = await start(hass, hass_client, config_entry, user)
    first = load_payload()
    second = of_account(load_payload(), "user")
    await app_writes(client, first)
    await app_writes(client, second)
    assert await post(client, first) == 200
    assert await post(client, second) == 200
    check_taken_over(hass, first)
    check_taken_over(hass, second)
    registry = er.async_get(hass)
    start_of_user = f"{ID_PREFIX}user_"
    for entity in er.async_entries_for_config_entry(registry, user.entry_id):
        assert entity.entity_id.split(".", 1)[1].startswith(start_of_user), (
            entity.entity_id
        )
    for entity in er.async_entries_for_config_entry(registry, config_entry.entry_id):
        assert not entity.entity_id.split(".", 1)[1].startswith(start_of_user), (
            entity.entity_id
        )
    assert f"event.{start_of_user}attention" in hass.states.async_entity_ids("event")

"""Tests of the buttons: what the app does for Home Assistant if Nestbox allows it."""

import asyncio
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.button import ANSWER_LIMIT
from custom_components.nestbox.const import EVENT_ACTION, EVENT_ACTION_DONE

from .common import (
    SLUG,
    ListeningApp,
    folders,
    load_payload,
    make_entry,
    pass_time,
    post,
    start,
)

ALL = ["restart_folder", "check_update", "backup_now"]
RESTART_ENTRY = "button.nestbox_restart_entry"
RESTART_WORK = "button.nestbox_restart_my_work"
UPDATE = "button.nestbox_check_update"
BACKUP = "button.nestbox_backup_now"
OK = {"status": "ok", "message": "done"}


def offering(*actions: str) -> dict[str, Any]:
    """Return the app's data with these actions on offer."""
    return load_payload() | {"actions": list(actions)}


def buttons(hass: HomeAssistant) -> dict[str, str]:
    """Return the state of every button."""
    return {state.entity_id: state.state for state in hass.states.async_all("button")}


def registered(hass: HomeAssistant, entry: MockConfigEntry) -> set[str]:
    """Return the ids of the buttons in the registry."""
    return {
        item.entity_id
        for item in er.async_entries_for_config_entry(
            er.async_get(hass), entry.entry_id
        )
        if item.domain == "button"
    }


async def press(
    hass: HomeAssistant, entity_id: str, context: Context | None = None
) -> None:
    """Press a button."""
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id}, blocking=True, context=context
    )


async def test_none_without_actions(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """There is a button for what the app offers, and for nothing else."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, offering()) == 200
    assert buttons(hass) == {}
    assert registered(hass, config_entry) == set()

    assert await post(client, offering("backup_now", "something_new")) == 200
    assert buttons(hass) == {BACKUP: "unknown"}
    assert await post(client, offering(*ALL)) == 200
    assert set(buttons(hass)) == {RESTART_ENTRY, RESTART_WORK, UPDATE, BACKUP}


async def test_names(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Each says what it does; the update is not only looked for."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, offering(*ALL)) == 200
    assert {
        state.entity_id: state.attributes["friendly_name"]
        for state in hass.states.async_all("button")
    } == {
        RESTART_ENTRY: "Nestbox Restart folder entry",
        RESTART_WORK: 'Nestbox Restart folder my "work" é',
        UPDATE: "Nestbox Check for and install Claude Code updates",
        BACKUP: "Nestbox Back up now",
    }


@pytest.mark.parametrize(
    ("entity_id", "asked"),
    [
        (RESTART_WORK, {"action": "restart_folder", "folder": 'my "work" é'}),
        (UPDATE, {"action": "check_update"}),
        (BACKUP, {"action": "backup_now"}),
    ],
)
async def test_press(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    entity_id: str,
    asked: dict[str, str],
) -> None:
    """The app is asked, and an error it answers with is told."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, offering(*ALL)) == 200
    # Another app's answer is not this one's.
    app = ListeningApp(
        hass, EVENT_ACTION, EVENT_ACTION_DONE, {"app": "other", "status": "error"}, OK
    )
    context = Context()
    await press(hass, entity_id, context)
    assert buttons(hass)[entity_id] not in ("unknown", "unavailable")
    (request,) = app.requests
    assert request.data == {"id": request.data["id"], "app": SLUG} | asked
    assert request.context is context


async def test_press_fails(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app's own words are in the error; without an answer it says so."""

    async def error() -> HomeAssistantError:
        with pytest.raises(HomeAssistantError) as raised:
            await press(hass, BACKUP)
        assert "{" not in str(raised.value)
        return raised.value

    client = await start(hass, hass_client, config_entry)
    assert await post(client, offering(*ALL)) == 200
    assert (await error()).translation_key == "not_listening"

    app = ListeningApp(
        hass,
        EVENT_ACTION,
        EVENT_ACTION_DONE,
        {"status": "error", "message": "The destination cannot be used."},
    )
    refused = await error()
    assert refused.translation_key == "action_failed"
    assert "The destination cannot be used." in str(refused)

    app.answers = ()
    assert ANSWER_LIMIT == 60
    with patch("custom_components.nestbox.button.ANSWER_LIMIT", 0.01):
        assert (await error()).translation_key == "no_answer"

    pressed = hass.async_create_task(error())
    await asyncio.sleep(0)
    await hass.config_entries.async_unload(config_entry.entry_id)
    assert (await pressed).translation_key == "wait_ended"


async def test_the_actions_are_no_longer_offered(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The buttons stay and cannot be pressed, until the app offers them again."""
    client = await start(hass, hass_client, config_entry)
    app = ListeningApp(hass, EVENT_ACTION, EVENT_ACTION_DONE, OK)
    everything = {RESTART_ENTRY, RESTART_WORK, UPDATE, BACKUP}
    assert await post(client, offering(*ALL)) == 200
    away = dict.fromkeys(everything, "unavailable")
    for payload in (offering(), offering(*ALL) | {"stopping": True}):
        assert await post(client, payload) == 200
        assert buttons(hass) == away
        await press(hass, BACKUP)
        assert app.requests == []
        assert await post(client, offering(*ALL)) == 200
        assert "unavailable" not in buttons(hass).values()
    await pass_time(hass, freezer, 181)
    assert buttons(hass) == away
    assert await post(client, offering("backup_now")) == 200
    assert buttons(hass) == away | {BACKUP: "unknown"}

    # Loaded again meanwhile, they come back under what the user named them.
    er.async_get(hass).async_update_entity(BACKUP, new_entity_id="button.mine")
    assert await post(client, offering()) == 200
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    assert await post(client, offering()) == 200
    everything = everything - {BACKUP} | {"button.mine"}
    assert buttons(hass) == dict.fromkeys(everything, "unavailable")
    assert registered(hass, config_entry) == everything
    assert await post(client, offering(*ALL)) == 200
    assert set(buttons(hass)) == everything
    assert "unavailable" not in buttons(hass).values()


async def test_renamed_and_disabled(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The user's own id and a disabled button are no reason to turn the app down."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, offering(*ALL)) == 200
    app = ListeningApp(hass, EVENT_ACTION, EVENT_ACTION_DONE, OK)
    registry = er.async_get(hass)
    registry.async_update_entity(RESTART_ENTRY, new_entity_id="button.mine")
    registry.async_update_entity(BACKUP, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    for _ in range(2):
        assert await post(client, offering(*ALL)) == 200
        assert set(buttons(hass)) == {"button.mine", RESTART_WORK, UPDATE}
        await press(hass, "button.mine")
        assert app.requests[-1].data["folder"] == "entry"
        assert await hass.config_entries.async_reload(config_entry.entry_id)
    assert len(app.requests) == 2


async def test_a_folder_goes(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Its button goes with it, also while no action is offered."""
    client = await start(hass, hass_client, config_entry)
    offered = {"actions": ALL}
    three = folders(("entry", "entry"), ("docs", "docs"), ("lab", "lab"))
    assert await post(client, three | offered) == 200
    ids = {f"button.nestbox_restart_{name}" for name in ("entry", "docs", "lab")}
    assert set(buttons(hass)) == ids | {UPDATE, BACKUP}

    two = folders(("entry", "entry"), ("docs", "docs"))
    assert await post(client, two | offered) == 200
    ids.remove("button.nestbox_restart_lab")
    assert (
        set(buttons(hass)) == registered(hass, config_entry) == ids | {UPDATE, BACKUP}
    )

    assert await post(client, folders(("entry", "entry")) | {"actions": []}) == 200
    ids.remove("button.nestbox_restart_docs")
    assert (
        set(buttons(hass)) == registered(hass, config_entry) == ids | {UPDATE, BACKUP}
    )


async def test_two_apps(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Each app has buttons of its own, and is asked by its own."""
    dev = make_entry("local_nestbox_dev", "Nestbox (dev)")
    client = await start(hass, hass_client, config_entry, dev)
    second = {"app": {"slug": "local_nestbox_dev", "version": "0.2.3.2"}}
    assert await post(client, offering("backup_now")) == 200
    assert await post(client, offering("backup_now", "restart_folder") | second) == 200
    other = "button.nestbox_dev_back_up_now"
    assert registered(hass, config_entry) == {BACKUP}
    assert other in registered(hass, dev)
    app = ListeningApp(
        hass, EVENT_ACTION, EVENT_ACTION_DONE, OK | {"app": "local_nestbox_dev"}
    )
    await press(hass, other)
    assert app.requests[0].data["app"] == "local_nestbox_dev"

    # One of them allows nothing any more.
    assert await post(client, offering() | second) == 200
    assert buttons(hass)[other] == "unavailable"
    assert buttons(hass)[BACKUP] == "unknown"
    await hass.config_entries.async_remove(dev.entry_id)
    assert set(buttons(hass)) == {BACKUP}

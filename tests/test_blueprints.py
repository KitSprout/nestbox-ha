"""Tests of the blueprints, each made into an automation as a user does."""

from pathlib import Path
import re
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.automation import DOMAIN as AUTOMATION
from homeassistant.components.blueprint import (
    BLUEPRINT_SCHEMA,
    Blueprint,
    DomainBlueprints,
)
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml_dict
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.app import account_title
from custom_components.nestbox.const import ID_PREFIX
from custom_components.nestbox.models import parse_payload

from .common import account_entry, load_payload, of_account, pass_time, post, start

ROOT = Path(__file__).parents[1]
FOLDER = ROOT / "blueprints" / "automation" / "nestbox"
NAMES = ("attention", "session", "usage")
WEEKLY = "sensor.nestbox_usage_weekly_all"
AT = "https://github.com/KitSprout/nestbox-ha/blob/main/"


def load(name: str) -> Blueprint:
    """Load a blueprint as Home Assistant does."""
    path = FOLDER / f"{name}.yaml"
    return Blueprint(
        load_yaml_dict(str(path)),
        path=path.name,
        expected_domain=AUTOMATION,
        schema=BLUEPRINT_SCHEMA,
    )


async def automate(hass: HomeAssistant, name: str, **inputs: Any) -> list[ServiceCall]:
    """Make an automation of a blueprint; return the notifications it sends."""
    with patch.object(DomainBlueprints, "_load_blueprint", return_value=load(name)):
        assert await async_setup_component(
            hass,
            AUTOMATION,
            {
                AUTOMATION: {
                    "id": name,
                    "alias": name,
                    "use_blueprint": {"path": f"{name}.yaml", "input": inputs},
                }
            },
        )
    await hass.async_block_till_done()
    automation = hass.states.get(f"automation.{name}")
    assert automation
    assert automation.state == "on"
    assert automation.attributes["mode"] == "queued"
    domain, service = inputs.get("notify_action", "notify.notify").split(".")
    return async_mock_service(hass, domain, service)


def sent(calls: list[ServiceCall]) -> list[tuple[str, str]]:
    """Return the notifications since the last look: title, message."""
    told = [(call.data["title"], call.data["message"]) for call in calls]
    calls.clear()
    return told


def test_all_are_here() -> None:
    """Every blueprint is tested, valid, and names its own address."""
    assert {path.stem for path in FOLDER.iterdir()} == set(NAMES)
    for name in NAMES:
        blueprint = load(name)
        assert blueprint.validate() is None
        assert blueprint.data["mode"] == "queued"
        path = (FOLDER / f"{name}.yaml").relative_to(ROOT)
        assert blueprint.metadata["source_url"] == f"{AT}{path}"
        # What the inputs name is used, and each used one can be chosen.
        text = (FOLDER / f"{name}.yaml").read_text("utf-8")
        assert set(re.findall(r"!input (\w+)", text)) == set(blueprint.inputs)


async def test_attention(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """One notification for each event that opens, and for its end if asked for."""
    client = await start(hass, hass_client, config_entry)
    calls = await automate(
        hass, "attention", event_types=["opened", "closed"], notify_action="notify.me"
    )
    payload = load_payload()
    events = payload["status"]["events"]
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert sent(calls) == []

    # Both in one of the app's data.
    payload["status"]["events"] = [
        events[0] | {"id": "a", "what": "The folder is down.", "folder": "entry"},
        events[0] | {"id": "b"},
        events[2],
    ]
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert sent(calls) == [
        ("Nestbox: settled", "No longer the case: The login ends soon."),
        ("Nestbox: needs you (entry)", "The folder is down. Sign in again."),
        ("Nestbox: needs you", "The login ends soon. Sign in again."),
    ]
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert sent(calls) == []


async def test_attention_by_default(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Without a choice only what opens is told, by notify.notify."""
    client = await start(hass, hass_client, config_entry)
    calls = await automate(hass, "attention")
    payload = load_payload()
    assert await post(client, payload) == 200
    payload["status"]["events"][0]["id"] = "a"
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert [title for title, _ in sent(calls)] == ["Nestbox: needs you"]


async def test_attention_of_an_account(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
) -> None:
    """A further account's notification names its app, as its device is named."""
    client = await start(hass, hass_client, account_entry("user"))
    calls = await automate(
        hass, "attention", event_entity=f"event.{ID_PREFIX}user_attention"
    )
    payload = of_account(load_payload(), "user")
    assert await post(client, payload) == 200
    payload["status"]["events"][0]["id"] = "a"
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert [title for title, _ in sent(calls)] == [
        f"{account_title('user')}: needs you"
    ]


async def test_session(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """One notification for each session that waits or is done, with title or without."""
    client = await start(hass, hass_client, config_entry)
    calls = await automate(hass, "session", event_types=["waiting", "finished"])
    payload = load_payload()
    first, second = payload["sessions"]["sessions"]
    assert await post(client, payload) == 200
    first["activity"] = "idle"
    second["activity"] = "waiting"
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert sent(calls) == [
        ("Nestbox: finished (entry)", "Tidy the notes"),
        ("Nestbox: waits for you (entry)", "example-host/entry/2"),
    ]
    first["activity"] = "turn"
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert sent(calls) == []


async def test_session_by_default(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Without a choice only a session that waits is told, by notify.notify."""
    client = await start(hass, hass_client, config_entry)
    calls = await automate(hass, "session")
    payload = load_payload()
    first, second = payload["sessions"]["sessions"]
    assert await post(client, payload) == 200
    first["activity"] = "idle"
    second["activity"] = "waiting"
    assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert [title for title, _ in sent(calls)] == ["Nestbox: waits for you (entry)"]


@pytest.mark.freeze_time("2026-12-24T10:00:00Z")
async def test_usage(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """One notification each time the limit is passed, whatever comes between."""
    await hass.config.async_set_time_zone("UTC")
    await start(hass, hass_client, config_entry)

    async def reads(
        percent: float | None, resets_at: str = "2026-12-28T05:00:00Z"
    ) -> Any:
        """Let the app send this reading, a minute after the last."""
        payload = load_payload()
        if percent is None:
            payload["usage"] = None
        else:
            quota = payload["usage"]["records"][0]["quotas"][1]
            quota |= {"percent": percent, "resets_at": resets_at}
        freezer.tick(60)
        # Not by a request, whose sign-in ends in the years that pass here.
        hub = config_entry.runtime_data
        assert (await hub.async_receive(parse_payload(payload))).complete
        await hass.async_block_till_done()
        return sent(calls)

    calls: list[ServiceCall] = []
    await reads(40)
    calls = await automate(hass, "usage", usage_sensor=WEEKLY, threshold=80)
    assert await reads(80) == []
    assert await reads(82) == [
        (
            "Nestbox: 82 % used",
            "Nestbox Usage, weekly, all models: more than 80 % is used. It resets on 2026-12-28 05:00.",
        )
    ]
    # Not at each new value, nor when the sensor had none for a while.
    for percent in (83, 95, None, 95):
        assert await reads(percent) == []
    await pass_time(hass, freezer, 181)
    state = hass.states.get(WEEKLY)
    assert state
    assert state.state == "unavailable"
    assert await reads(96) == []

    # After the reset it can be passed again.
    later = "2027-01-04T05:00:00Z"
    assert await reads(3, later) == []
    assert len(await reads(85, later)) == 1
    assert await reads(86, later) == []

    # Passed while nothing was read, after yet another reset.
    freezer.move_to("2027-01-06T10:00:00Z")
    await pass_time(hass, freezer, 181)
    much_later = "2027-01-11T05:00:00Z"
    assert len(await reads(90, much_later)) == 1
    assert await reads(None) == []
    assert await reads(91, much_later) == []


async def test_usage_after_a_restart(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A limit passed while Home Assistant was away is told by an automation that never ran."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    await hass.config_entries.async_unload(config_entry.entry_id)
    calls = await automate(hass, "usage", usage_sensor=WEEKLY, threshold=30)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert await post(client, load_payload()) == 200
    await hass.async_block_till_done()
    assert len(sent(calls)) == 1

"""Tests of the sensors."""

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from pytest_homeassistant.typing import ClientSessionGenerator
from syrupy.assertion import SnapshotAssertion

from .common import load_payload, post, shown, start

OFF_BY_DEFAULT = {
    "sensor.nestbox_claude_code_version",
    "sensor.nestbox_last_backup",
    "sensor.nestbox_memory_entry",
    "sensor.nestbox_memory_my_work",
    "sensor.nestbox_nestbox_version",
    "sensor.nestbox_reset_monthly_team",
    "sensor.nestbox_reset_session",
    "sensor.nestbox_reset_weekly_all",
    "sensor.nestbox_reset_weekly_scoped_opus",
    "sensor.nestbox_sessions",
}


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensors(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Every sensor, with all of the app's data."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    await snapshot_platform(hass, entity_registry, snapshot, config_entry.entry_id)
    sessions = hass.states.get("sensor.nestbox_sessions")
    assert sessions
    assert sessions.state_info
    assert "sessions" in sessions.state_info["unrecorded_attributes"]


async def test_off_by_default(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """What few need is there to be enabled."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    entries = er.async_entries_for_config_entry(entity_registry, config_entry.entry_id)
    assert {entry.entity_id for entry in entries if entry.disabled} == OFF_BY_DEFAULT


@pytest.mark.parametrize(
    ("name", "states"),
    [
        (
            "payload_not_set_up",
            {"sensor.nestbox_status": "not_set_up"},
        ),
        (
            "payload_no_status",
            {"sensor.nestbox_status": "not_running", "sensor.nestbox_run": "idle"},
        ),
    ],
)
async def test_without_status(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    name: str,
    states: dict[str, str],
) -> None:
    """Before there is a status only what is known has an entity."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload(name)) == 200
    assert shown(hass) == states


async def test_status_goes_missing(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Without a status only the state itself and the runs are known."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    assert await post(client, load_payload("payload_no_status")) == 200
    states = shown(hass)
    assert states.pop("sensor.nestbox_status") == "not_running"
    assert states.pop("sensor.nestbox_run") == "idle"
    assert set(states.values()) == {"unavailable"}


@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_other_parts_go_missing(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A part that was not read makes its own sensors unknown, and no others."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    before = shown(hass)
    parts: dict[str, Any] = dict.fromkeys(("sessions", "login", "backup", "usage"))
    assert await post(client, load_payload() | parts) == 200
    after = shown(hass)
    assert {
        entity_id for entity_id in before if before[entity_id] != after[entity_id]
    } == {
        "sensor.nestbox_last_backup",
        "sensor.nestbox_login_expires",
        "sensor.nestbox_reset_session",
        "sensor.nestbox_reset_weekly_all",
        "sensor.nestbox_sessions",
        "sensor.nestbox_usage_monthly_team",
        "sensor.nestbox_usage_session",
        "sensor.nestbox_usage_weekly_all",
    }
    assert after["sensor.nestbox_usage_session"] == "unknown"


async def test_reading_without_figures(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The figures of a failed reading do not count."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    payload["usage"]["records"][0]["state"] = "unavailable"
    assert await post(client, payload) == 200
    assert shown(hass)["sensor.nestbox_usage_session"] == "unknown"


async def test_words_not_known(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A word from a later Nestbox is an unknown state, not an error."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    payload["status"]["host"]["summary"] = "asleep"
    payload["status"]["host"]["logins"][0]["state"] = "borrowed"
    payload["status"]["folders"][0]["state"] = "unknown"
    payload["entities"].append({"entity_id": "sensor.nestbox_later"})
    assert await post(client, payload) == 200
    assert shown(hass)["sensor.nestbox_status"] == "unknown"
    assert shown(hass)["sensor.nestbox_login"] == "unknown"
    assert shown(hass)["sensor.nestbox_folder_entry"] == "unknown"
    assert "sensor.nestbox_later" not in shown(hass)


async def test_lists_not_read(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Counts of a list that was not read are unknown, its folders unavailable."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    payload = load_payload()
    payload["status"] |= {"folders": "unknown", "events": "unknown"}
    assert await post(client, payload) == 200
    assert shown(hass)["sensor.nestbox_sessions_waiting"] == "unknown"
    assert shown(hass)["sensor.nestbox_events_open"] == "unknown"
    assert shown(hass)["sensor.nestbox_folder_entry"] == "unavailable"


async def test_long_list_of_events(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The texts stay below the size Home Assistant keeps of a state."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    event = payload["status"]["events"][0]
    payload["status"]["events"] = [
        event | {"brief": brief} for brief in ("\u00e9" * 5000, "x" * 3000, "short")
    ]
    assert await post(client, payload) == 200
    state = hass.states.get("sensor.nestbox_events_open")
    assert state
    assert state.state == "3"
    assert state.attributes["briefs"] == ["\u00e9" * 5000, "short"]


async def test_app_stops(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app's last data say that it stops."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    assert await post(client, load_payload() | {"stopping": True}) == 200
    assert set(shown(hass).values()) == {"unavailable"}

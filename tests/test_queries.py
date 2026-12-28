"""Tests of the actions nestbox.get_sessions and nestbox.get_events."""

from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
import probatio
import pytest
from pytest_homeassistant.common import MockConfigEntry, MockUser
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.const import CONF_SESSION_TITLES, DOMAIN

from .common import load_payload, pass_time, post, start

QUERIES = ("get_sessions", "get_events")


async def ask(hass: HomeAssistant, action: str, **fields: Any) -> Any:
    """Call one of the queries."""
    return await hass.services.async_call(
        DOMAIN, action, fields, blocking=True, return_response=True
    )


async def test_sessions(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Every active session is told, or those that are asked for."""
    client = await start(hass, hass_client, config_entry)
    payload = load_payload()
    sessions = payload["sessions"]["sessions"]
    sessions.append(sessions[0] | {"folder": 'my "work" é', "activity": "unknown"})
    assert await post(client, payload) == 200
    first = {
        "title": "Tidy the notes",
        "address": "example-host/entry/1",
        "folder": "entry",
        "activity": "waiting",
        "model": "claude-opus-5",
        "context_percent": 42,
        "started_at": "2026-12-24T07:30:00Z",
    }
    second = {
        "title": None,
        "address": "example-host/entry/2",
        "folder": "entry",
        "activity": "turn",
        "model": None,
        "context_percent": None,
        "started_at": "2026-12-24T09:59:40Z",
    }
    third = first | {"folder": 'my "work" é', "activity": None}
    for fields, rows in (
        ({}, [first, second, third]),
        ({"folder": "entry"}, [first, second]),
        ({"folder": 'my "work" é'}, [third]),
        ({"activity": "waiting"}, [first]),
        ({"activity": ["turn", "waiting"]}, [first, second]),
        ({"folder": "entry", "activity": "idle"}, []),
    ):
        assert await ask(hass, "get_sessions", **fields) == {"sessions": rows}

    with pytest.raises(ServiceValidationError) as raised:
        await ask(hass, "get_sessions", folder="gone")
    assert raised.value.translation_key == "unknown_folder"
    with pytest.raises(probatio.Invalid):
        await ask(hass, "get_sessions", activity="asleep")


async def test_events(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The open events that need the user are told, the others not."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    assert await ask(hass, "get_events") == {
        "events": [
            {
                "id": "evt-7",
                "code": "login_ending",
                "folder": "",
                "what": "The login ends soon.",
                "todo": "Sign in again.",
                "started_at": "2026-12-24T08:00:00Z",
            },
            {
                "id": "evt-9",
                "code": "login_invalid",
                "folder": 'my "work" é',
                "what": "The folder cannot sign in.",
                "todo": "Sign in again.",
                "started_at": "2026-12-24T09:00:00Z",
            },
        ]
    }


async def test_without_titles(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_read_only_user: MockUser,
    config_entry: MockConfigEntry,
) -> None:
    """Every user may ask; with the option off nobody is told a title."""
    client = await start(hass, hass_client, config_entry)
    context = Context(user_id=hass_read_only_user.id)
    for shows, title in ((True, "Tidy the notes"), (False, None)):
        hass.config_entries.async_update_entry(
            config_entry, options={CONF_SESSION_TITLES: shows}
        )
        assert await hass.config_entries.async_reload(config_entry.entry_id)
        assert await post(client, load_payload()) == 200
        told = await hass.services.async_call(
            DOMAIN,
            "get_sessions",
            blocking=True,
            context=context,
            return_response=True,
        )
        assert isinstance(told, dict)
        assert told["sessions"][0]["title"] == title  # type: ignore[index,call-overload]


@pytest.mark.parametrize("action", QUERIES)
async def test_without_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    action: str,
) -> None:
    """What is not known now is an error, not an empty list."""

    async def error() -> str | None:
        with pytest.raises(HomeAssistantError) as raised:
            await ask(hass, action)
        assert "{" not in str(raised.value)
        return raised.value.translation_key

    client = await start(hass, hass_client, config_entry)
    assert await error() == "no_data"
    assert await post(client, load_payload("payload_not_set_up")) == 200
    assert await error() == "not_set_up"
    unread = load_payload() | {"status": None, "sessions": None}
    for payload, key in (
        (load_payload(), None),
        (unread, "not_read"),
        (load_payload() | {"stopping": True}, "no_data"),
        (load_payload(), None),
    ):
        assert await post(client, payload) == 200
        if key is None:
            assert await ask(hass, action)
        else:
            assert await error() == key
    await pass_time(hass, freezer, 181)
    assert await error() == "no_data"

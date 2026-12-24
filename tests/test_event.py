"""Tests of the events: what happened between two of the app's data."""

from collections.abc import Callable
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import CoreState, Event, HomeAssistant, State
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    mock_restore_cache_with_extra_data,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.const import DOMAIN, EVENT_RUN_DONE
from custom_components.nestbox.differ import (
    RUN_ENDS,
    Known,
    Occurrence,
    diff,
    run_finished,
)
from custom_components.nestbox.models import parse_payload

from .common import SLUG, load_payload, make_entry, pass_time, post, start

ATTENTION = "event.nestbox_attention"
SESSION = "event.nestbox_session"
RUN = "event.nestbox_run_finished"
ENTITIES = {ATTENTION, SESSION, RUN}
TITLE = "Tidy the notes"

type Change = Callable[[dict[str, Any]], None]


def changed(*changes: Change) -> dict[str, Any]:
    """Return the app's data after these changes."""
    payload = load_payload()
    for change in changes:
        change(payload)
    return payload


def new_event(event_id: str, **fields: Any) -> Change:
    """Let another event be open, which needs the user."""

    def change(payload: dict[str, Any]) -> None:
        events = payload["status"]["events"]
        events.insert(0, events[0] | {"id": event_id} | fields)

    return change


def no_event(event_id: str) -> Change:
    """Let an event be over."""

    def change(payload: dict[str, Any]) -> None:
        payload["status"]["events"] = [
            event for event in payload["status"]["events"] if event["id"] != event_id
        ]

    return change


def session(activity: str, number: int = 0) -> Change:
    """Let a session do something."""

    def change(payload: dict[str, Any]) -> None:
        payload["sessions"]["sessions"][number]["activity"] = activity

    return change


def new_session(session_id: str, activity: str) -> Change:
    """Let another session be active."""

    def change(payload: dict[str, Any]) -> None:
        sessions = payload["sessions"]["sessions"]
        sessions.append(sessions[0] | {"id": session_id, "activity": activity})

    return change


def without(part: str) -> Change:
    """Let a part of the data not be read."""
    return lambda payload: payload.update({part: None})


def follow(*payloads: dict[str, Any]) -> list[tuple[str, str, Any]]:
    """Return what happens with these data in turn: entity, type, folder."""
    known = Known()
    happened: list[Occurrence] = []
    for payload in payloads:
        known, occurrences = diff(known, parse_payload(payload))
        happened += occurrences
    return [(item.entity, item.type, item.attributes["folder"]) for item in happened]


BASE = load_payload()


@pytest.mark.parametrize(
    ("payloads", "happened"),
    [
        ([BASE], []),
        ([BASE, BASE], []),
        ([BASE, changed(new_event("evt-10"))], [("attention", "opened", "")]),
        (
            [BASE, changed(new_event("evt-10", folder="entry"), no_event("evt-7"))],
            [("attention", "closed", ""), ("attention", "opened", "entry")],
        ),
        # One that goes on by itself is not the user's.
        ([BASE, changed(new_event("evt-10", needs_user=False))], []),
        ([BASE, changed(no_event("evt-8"))], []),
        ([BASE, changed(new_event("evt-10", id=None))], []),
        (
            [
                changed(new_event("evt-10", needs_user=False)),
                changed(new_event("evt-10")),
            ],
            [("attention", "opened", "")],
        ),
        # What could not be read has not changed.
        ([BASE, changed(without("status")), BASE], []),
        ([BASE, load_payload("payload_not_set_up"), BASE], []),
        ([BASE, changed(without("sessions")), BASE], []),
        ([BASE, changed(session("unknown")), BASE], []),
        # Each part is compared with its own first reading.
        ([changed(without("status")), BASE], []),
        ([changed(without("sessions")), BASE], []),
        (
            [changed(without("sessions")), changed(new_event("evt-10"))],
            [("attention", "opened", "")],
        ),
    ],
)
def test_what_happened(
    payloads: list[dict[str, Any]], happened: list[tuple[str, str, Any]]
) -> None:
    """Events that need the user open and close; the first reading is no news."""
    assert follow(*payloads) == happened


@pytest.mark.parametrize(
    ("before", "after", "kind"),
    [
        ("turn", "waiting", "waiting"),
        ("background", "waiting", "waiting"),
        ("idle", "waiting", "waiting"),
        ("something_new", "waiting", "waiting"),
        ("turn", "idle", "finished"),
        ("background", "idle", "finished"),
        ("waiting", "idle", "finished"),
        ("waiting", "waiting", None),
        ("waiting", "turn", None),
        ("idle", "turn", None),
        ("turn", "background", None),
        ("idle", "idle", None),
        ("something_new", "idle", None),
        ("turn", "unknown", None),
    ],
)
def test_sessions(before: str, after: str, kind: str | None) -> None:
    """A session waits for the user, or is done, whatever steps were not seen."""
    happened = follow(changed(session(before)), changed(session(after)))
    assert happened == ([("session", kind, "entry")] if kind else [])


def test_new_and_ended_sessions() -> None:
    """A new session that waits is news; one that is gone, or idle at once, is not."""
    waiting = changed(new_session("new", "waiting"))
    assert follow(BASE, waiting) == [("session", "waiting", "entry")]
    assert follow(waiting, BASE) == []
    assert follow(BASE, changed(new_session("new", "idle"))) == []
    assert follow(BASE, changed(new_session("new", "unknown"))) == []


def test_run_ends() -> None:
    """Each end of a run has its type; a word that is not known has none."""
    for status in RUN_ENDS:
        occurrence = run_finished({"status": status, "folder": "a", "duration_s": 3})
        assert occurrence == Occurrence(
            "run_finished", status, {"folder": "a", "duration_s": 3}
        )
    assert run_finished({"status": "new"}) is None
    assert run_finished({}) is None


async def automate(hass: HomeAssistant) -> list[Event]:
    """Have an automation for every event; return the list of what they do."""
    types = {
        ATTENTION: ["opened", "closed"],
        SESSION: ["waiting", "finished"],
        RUN: list(RUN_ENDS),
    }
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "alias": entity_id,
                    "mode": "queued",
                    "triggers": {
                        "trigger": "event.received",
                        "target": {"entity_id": entity_id},
                        "options": {"event_type": event_types},
                    },
                    "actions": {
                        "event": "automated",
                        "event_data": {
                            "entity": entity_id,
                            "type": "{{ trigger.to_state.attributes.event_type }}",
                        },
                    },
                }
                for entity_id, event_types in types.items()
            ]
        },
    )
    await hass.async_block_till_done()
    return async_capture_events(hass, "automated")


def told(events: list[Event]) -> list[tuple[str, str]]:
    """Return what the automations were started by, and forget it."""
    result = [(event.data["entity"], event.data["type"]) for event in events]
    events.clear()
    return result


def writes(events: list[Event], entity_id: str) -> list[tuple[str, str | None]]:
    """Return the states written for an entity, each with its type of event."""
    return [
        (new.state, new.attributes.get("event_type"))
        for event in events
        if event.data["entity_id"] == entity_id
        and (new := event.data["new_state"]) is not None
    ]


async def test_from_the_first_data_on(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The first data are no news; each later event starts its automation once."""
    client = await start(hass, hass_client, config_entry)
    automated = await automate(hass)
    assert not hass.states.async_entity_ids("event")
    assert await post(client, load_payload()) == 200
    await hass.async_block_till_done()
    assert set(hass.states.async_entity_ids("event")) == ENTITIES
    assert {state.state for state in hass.states.async_all("event")} == {"unknown"}
    assert told(automated) == []

    events = async_capture_events(hass, EVENT_STATE_CHANGED)
    payload = changed(
        new_event("evt-10", folder="entry", code="disk_low"),
        new_event("evt-11"),
        session("idle"),
        session("waiting", 1),
    )
    for _ in range(2):
        assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert told(automated) == [
        (ATTENTION, "opened"),
        (ATTENTION, "opened"),
        (SESSION, "finished"),
        (SESSION, "waiting"),
    ]
    # Two events in one data are two states.
    for entity_id in (ATTENTION, SESSION):
        assert len({state for state, _ in writes(events, entity_id)}) == 2

    state = hass.states.get(ATTENTION)
    assert state
    assert state.attributes["code"] == "disk_low"
    assert state.attributes["folder"] == "entry"
    assert state.attributes["what"] == "The login ends soon."
    assert state.attributes["todo"] == "Sign in again."

    assert await post(client, changed(no_event("evt-7"))) == 200
    await hass.async_block_till_done()
    # What closed is told with what it was.
    assert told(automated)[:3] == [(ATTENTION, "closed")] * 3
    state = hass.states.get(ATTENTION)
    assert state
    assert state.attributes["event_type"] == "closed"
    assert state.attributes["code"] == "login_ending"


async def test_session_attributes(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A session's event says which session it is."""
    client = await start(hass, hass_client, config_entry)
    for payload in (load_payload(), changed(session("idle"))):
        assert await post(client, payload) == 200
    state = hass.states.get(SESSION)
    assert state
    assert state.attributes["folder"] == "entry"
    assert state.attributes["title"] == TITLE
    assert state.attributes["address"] == "example-host/entry/1"


@pytest.mark.parametrize("silent", [True, False])
async def test_back_from_unavailable(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    silent: bool,
) -> None:
    """The last state is written before the new one, which a trigger else misses."""
    client = await start(hass, hass_client, config_entry)
    automated = await automate(hass)
    for payload in (load_payload(), changed(new_event("evt-10"))):
        assert await post(client, payload) == 200
    last = hass.states.get(ATTENTION)
    assert last
    if silent:
        await pass_time(hass, freezer, 181)
    else:
        assert await post(client, changed(new_event("evt-10"), without("status")))
    unavailable = hass.states.get(ATTENTION)
    assert unavailable
    assert unavailable.state == "unavailable"
    told(automated)

    events = async_capture_events(hass, EVENT_STATE_CHANGED)
    freezer.tick(30)
    assert await post(client, load_payload()) == 200
    await hass.async_block_till_done()
    first, second = writes(events, ATTENTION)
    assert first == (last.state, "opened")
    assert second[1] == "closed"
    assert second[0] > first[0]
    assert told(automated) == [(ATTENTION, "closed")]


async def test_after_a_restart(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_storage: dict[str, Any],
    config_entry: MockConfigEntry,
) -> None:
    """What was known does not happen again; what is new starts an automation, once."""
    known, _ = diff(Known(), parse_payload(load_payload()))
    hass_storage[f"{DOMAIN}.{config_entry.entry_id}"] = {
        "version": 1,
        "data": {"events": known.events, "sessions": known.sessions},
    }
    config_entry.add_to_hass(hass)
    for key in ("attention", "session", "run_finished"):
        er.async_get(hass).async_get_or_create(
            "event",
            DOMAIN,
            f"{SLUG}_{key}",
            config_entry=config_entry,
            suggested_object_id=f"nestbox_{key}",
        )
    before = "2026-12-24T09:00:00.000+00:00"
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(ATTENTION, before),
                {
                    "last_event_type": "opened",
                    "last_event_attributes": {"code": "login_ending"},
                },
            )
        ],
    )
    hass.set_state(CoreState.not_running)
    client = await start(hass, hass_client)
    automated = await automate(hass)
    await hass.async_start()
    await hass.async_block_till_done()
    state = hass.states.get(ATTENTION)
    assert state
    assert state.state == "unavailable"

    events = async_capture_events(hass, EVENT_STATE_CHANGED)
    payload = changed(new_event("evt-10", code="login_invalid"))
    for _ in range(2):
        assert await post(client, payload) == 200
    await hass.async_block_till_done()
    assert told(automated) == [(ATTENTION, "opened")]
    first, second = writes(events, ATTENTION)
    assert first == (before, "opened")
    assert second[1] == "opened"
    assert second[0] > before
    state = hass.states.get(ATTENTION)
    assert state
    assert state.attributes["code"] == "login_invalid"


async def test_known_goes_with_the_entry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_storage: dict[str, Any],
    config_entry: MockConfigEntry,
) -> None:
    """What was known is kept over a reload, and forgotten with the entry."""
    key = f"{DOMAIN}.{config_entry.entry_id}"
    client = await start(hass, hass_client, config_entry)
    automated = await automate(hass)
    assert await post(client, load_payload()) == 200
    assert set(hass_storage[key]["data"]["events"]) == {"evt-7", "evt-9"}

    assert await hass.config_entries.async_reload(config_entry.entry_id)
    assert await post(client, changed(new_event("evt-10"))) == 200
    await hass.async_block_till_done()
    assert told(automated) == [(ATTENTION, "opened")]

    await hass.config_entries.async_remove(config_entry.entry_id)
    assert key not in hass_storage


async def test_runs(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The end of each run of this app is an event."""
    client = await start(hass, hass_client, config_entry)
    automated = await automate(hass)
    answer = {"id": "1", "folder": "entry", "result": "secret", "duration_s": 12}
    # Before the first data there is no entity yet to tell it.
    hass.bus.async_fire(EVENT_RUN_DONE, answer | {"app": SLUG, "status": "ok"})
    assert await post(client, load_payload()) == 200
    await hass.async_block_till_done()
    assert told(automated) == [(RUN, "ok")]

    for app, status in (
        (SLUG, "timeout"),
        ("local_nestbox_dev", "ok"),
        (None, "ok"),
        (SLUG, "new"),
        (SLUG, "error"),
    ):
        hass.bus.async_fire(EVENT_RUN_DONE, answer | {"app": app, "status": status})
    await hass.async_block_till_done()
    assert told(automated) == [(RUN, "timeout"), (RUN, "error")]
    state = hass.states.get(RUN)
    assert state
    assert state.attributes["folder"] == "entry"
    assert state.attributes["duration_s"] == 12
    assert "secret" not in str(state.attributes)

    # Nestbox may not answer meanwhile.
    assert await post(client, changed(without("status"))) == 200
    state = hass.states.get(RUN)
    assert state
    assert state.state != "unavailable"

    await hass.config_entries.async_unload(config_entry.entry_id)
    hass.bus.async_fire(EVENT_RUN_DONE, answer | {"app": SLUG, "status": "ok"})
    await hass.async_block_till_done()
    assert told(automated) == []


async def test_run_ends_while_the_app_is_away(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An app that starts answers the runs of before first, then sends its data."""
    client = await start(hass, hass_client, config_entry)
    automated = await automate(hass)
    assert await post(client, load_payload()) == 200
    assert await post(client, load_payload() | {"stopping": True}) == 200
    hass.bus.async_fire(EVENT_RUN_DONE, {"app": SLUG, "status": "interrupted"})
    await hass.async_block_till_done()
    assert told(automated) == []
    assert await post(client, load_payload()) == 200
    await hass.async_block_till_done()
    assert told(automated) == [(RUN, "interrupted")]


async def test_renamed_and_disabled(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An event under a name of the user's goes on; a disabled one is no error."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    registry = er.async_get(hass)
    registry.async_update_entity(ATTENTION, new_entity_id="event.mine")
    registry.async_update_entity(SESSION, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    payload = changed(new_event("evt-10"), session("idle"))
    assert await post(client, payload) == 200
    state = hass.states.get("event.mine")
    assert state
    assert state.attributes["event_type"] == "opened"
    assert set(hass.states.async_entity_ids("event")) == {"event.mine", RUN}


async def test_two_apps(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Each app has events of its own, named after its device."""
    dev = make_entry("local_nestbox_dev", "Nestbox (dev)")
    client = await start(hass, hass_client, config_entry, dev)
    second = {"app": {"slug": "local_nestbox_dev", "version": "0.2.3.2"}}
    for payload in (load_payload(), changed(new_event("evt-10"))):
        assert await post(client, load_payload()) == 200
        assert await post(client, payload | second) == 200
    first = hass.states.get(ATTENTION)
    assert first
    assert first.state == "unknown"
    other = hass.states.get("event.nestbox_dev_needs_you")
    assert other
    assert other.attributes["event_type"] == "opened"


async def test_without_titles(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The option takes the titles from every state, the last event's included."""
    client = await start(hass, hass_client, config_entry)
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        f"{SLUG}_sessions",
        config_entry=config_entry,
        suggested_object_id="nestbox_sessions",
        disabled_by=None,
    )
    for payload in (load_payload(), changed(session("idle"))):
        assert await post(client, payload) == 200

    def titles() -> list[Any]:
        event = hass.states.get(SESSION)
        sensor = hass.states.get("sensor.nestbox_sessions")
        assert event
        assert sensor
        return [event.attributes["title"], sensor.attributes["sessions"][0]["title"]]

    assert titles() == [TITLE, TITLE]
    flow = await hass.config_entries.options.async_init(config_entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {"session_titles": False}
    )
    await hass.async_block_till_done()
    assert await post(client, changed(session("idle"))) == 200
    assert titles() == [None, None]
    assert await post(client, load_payload()) == 200
    state = hass.states.get(SESSION)
    assert state
    assert state.attributes["event_type"] == "waiting"
    assert titles() == [None, None]
    assert TITLE not in str([state.as_dict() for state in hass.states.async_all()])
    # A payload without sessions has none to hide.
    assert await post(client, changed(without("sessions"))) == 200

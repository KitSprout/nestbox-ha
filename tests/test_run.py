"""Tests of the action nestbox.run."""

import asyncio
from collections.abc import Mapping
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, EVENT_SERVICE_REGISTERED
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers.service import async_get_all_descriptions
from homeassistant.setup import async_setup_component
import probatio
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    MockUser,
    async_capture_events,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.const import (
    DOMAIN,
    EVENT_RUN,
    EVENT_RUN_DONE,
)
from custom_components.nestbox.runs import ANSWER_LIMIT

from .common import (
    SLUG,
    ListeningApp,
    folders,
    load_payload,
    make_entry,
    pass_time,
    post,
    start,
    supervisor,
)

ANSWER = {
    "folder": "entry",
    "status": "ok",
    "result": "Three lines.",
    "exit_code": 0,
    "duration_s": 12,
    "truncated": False,
}
RETURNED = {key: value for key, value in ANSWER.items() if key != "folder"}
NO_ANSWER = {
    "status": "no_answer",
    "result": "",
    "exit_code": None,
    "duration_s": None,
    "truncated": False,
}


def listening(hass: HomeAssistant, *answers: dict[str, Any]) -> ListeningApp:
    """Have an app hear the runs."""
    return ListeningApp(hass, EVENT_RUN, EVENT_RUN_DONE, *answers)


async def run(
    hass: HomeAssistant, context: Context | None = None, **fields: Any
) -> Any:
    """Call the action as an automation does; a field that is None is left out."""
    data = {"folder": "entry", "prompt": "Hello"} | fields
    return await hass.services.async_call(
        DOMAIN,
        "run",
        {key: value for key, value in data.items() if value is not None},
        blocking=True,
        context=context,
        return_response=True,
    )


async def refusal(hass: HomeAssistant, **fields: Any) -> HomeAssistantError:
    """Return the error the action raises at once."""
    with pytest.raises(HomeAssistantError) as raised:
        await run(hass, **fields)
    assert raised.value.translation_domain == DOMAIN
    # The text is there and names what it has to.
    assert "{" not in str(raised.value)
    assert str(raised.value) != raised.value.translation_key
    return raised.value


async def test_run(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app gets the request, and its answer is returned."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    # The app answers at once, so the answer comes before the event's sender goes on.
    app = listening(hass, ANSWER)
    context = Context()
    assert await run(hass, context, timeout="60", model="opus") == RETURNED
    request = app.requests[0]
    assert request.context is context
    assert request.data == {
        "id": request.data["id"],
        "app": SLUG,
        "folder": "entry",
        "prompt": "Hello",
        "timeout": 60,
        "model": "opus",
    }
    # Without a model the event has none, and each run has an id of its own.
    for model in (None, ""):
        assert await run(hass, model=model) == RETURNED
        assert app.requests[-1].data.keys() == request.data.keys() - {"model"}
        assert app.requests[-1].data["timeout"] == 900
    assert len({request.data["id"] for request in app.requests}) == 3
    assert hass.bus.async_listeners()[EVENT_RUN_DONE] == 1


@pytest.mark.parametrize(
    "status",
    ["error", "timeout", "busy", "disabled", "not_ready", "interrupted", "new"],
)
async def test_every_status_is_returned(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    status: str,
) -> None:
    """What became of the run is no error of the action."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    listening(hass, {"status": status, "result": "why", "exit_code": None})
    assert await run(hass) == NO_ANSWER | {"status": status, "result": "why"}


async def test_the_answer_ends_without_a_line_break(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A template can compare the answer; its other line breaks stay."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    listening(hass, ANSWER | {"result": "One\n\nTwo\n"})
    assert (await run(hass))["result"] == "One\n\nTwo"


async def test_no_answer(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """What is not this run's answer does not count; the wait has an end."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    listening(
        hass,
        ANSWER | {"id": "another"},
        ANSWER | {"app": "local_nestbox_dev"},
        # This app names itself.
        ANSWER | {"app": None},
    )
    assert ANSWER_LIMIT == 60
    with patch("custom_components.nestbox.runs.ANSWER_LIMIT", -0.95):
        assert await run(hass, timeout=1) == NO_ANSWER
    assert hass.bus.async_listeners()[EVENT_RUN_DONE] == 1


async def test_two_at_once(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Each run gets its own answer; a second answer changes nothing."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    app = listening(hass)
    calls = [
        hass.async_create_task(run(hass, prompt=prompt)) for prompt in ("one", "two")
    ]
    await asyncio.sleep(0)
    for request in reversed(app.requests):
        for result in (request.data["prompt"], "late"):
            app.answer(**ANSWER | {"id": request.data["id"], "result": result})
    assert [(await call)["result"] for call in calls] == ["one", "two"]


async def test_without_a_response(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An automation may leave the answer out."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    app = listening(hass, ANSWER)
    data = {"folder": "entry", "prompt": "Hello"}
    await hass.services.async_call(DOMAIN, "run", data, blocking=True)
    assert len(app.requests) == 1


async def test_who_may_call(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    hass_admin_user: MockUser,
    hass_read_only_user: MockUser,
    config_entry: MockConfigEntry,
) -> None:
    """An administrator and an automation may, another user may not."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    app = listening(hass, ANSWER)
    with pytest.raises(Unauthorized):
        await run(hass, Context(user_id=hass_read_only_user.id))
    assert app.requests == []
    assert await run(hass, Context(user_id=hass_admin_user.id)) == RETURNED

    # What a user without the right did starts the automation; it runs as itself.
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "triggers": {"trigger": "event", "event_type": "go"},
                "actions": [
                    {
                        "action": "nestbox.run",
                        "data": {"folder": "entry", "prompt": "Hello"},
                        "response_variable": "answer",
                    },
                    {"event": "told", "event_data": {"result": "{{ answer.result }}"}},
                ],
            }
        },
    )
    told = async_capture_events(hass, "told")
    hass.bus.async_fire("go", context=Context(user_id=hass_read_only_user.id))
    await hass.async_block_till_done()
    assert [event.data for event in told] == [{"result": "Three lines."}]


@pytest.mark.parametrize(
    ("changes", "key"),
    [
        ({"stopping": True}, "no_data"),
        ({"installed": False}, "not_set_up"),
        ({"runs": {"enabled": False}}, "runs_off"),
        (
            {
                "status": load_payload()["status"]
                | {"host": {"logins": [{"state": "invalid"}]}}
            },
            "login_invalid",
        ),
    ],
)
async def test_refused_by_the_apps_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    changes: dict[str, Any],
    key: str,
) -> None:
    """A run that cannot work fails at once, and the text says what to do."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload() | changes) == 200
    app = listening(hass, ANSWER)
    error = await refusal(hass)
    assert error.translation_key == key
    assert not isinstance(error, ServiceValidationError)
    assert app.requests == []


async def test_refused_after_silence(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An app that sent data and does no more is not asked."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    app = listening(hass, ANSWER)
    await pass_time(hass, freezer, 181)
    assert (await refusal(hass)).translation_key == "no_data"
    assert app.requests == []


async def test_refused_input(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """What the caller can put right is the caller's error."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    app = listening(hass, ANSWER)
    error = await refusal(hass, folder="Entry")
    assert error.translation_key == "unknown_folder"
    assert "Entry" in str(error)
    assert 'entry, my "work" é' in str(error)
    assert isinstance(error, ServiceValidationError)
    for prompt in ("", " \n"):
        error = await refusal(hass, prompt=prompt)
        assert error.translation_key == "no_prompt"
        assert isinstance(error, ServiceValidationError)
    for fields in (
        {"timeout": 0},
        {"timeout": 3601},
        {"timeout": "soon"},
        {"folder": None},
        {"prompt": None},
        {"more": 1},
    ):
        with pytest.raises(probatio.Invalid):
            await run(hass, **fields)
    assert app.requests == []

    # The folders stay known while Nestbox does not answer; the app then says so.
    assert await post(client, load_payload() | {"status": None}) == 200
    assert (await refusal(hass, folder="gone")).translation_key == "unknown_folder"
    assert await run(hass) == RETURNED


async def test_nobody_listens(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A request nobody hears is not waited for."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    assert (await refusal(hass)).translation_key == "not_listening"


async def test_which_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """With several apps one has to be named; with one it need not be."""
    dev = make_entry("local_nestbox_dev", "Nestbox (dev)")
    client = await start(hass, hass_client, config_entry, dev)
    assert await post(client, load_payload()) == 200
    app = listening(hass, ANSWER)
    error = await refusal(hass)
    assert error.translation_key == "several_apps"
    assert isinstance(error, ServiceValidationError)
    assert await run(hass, config_entry_id=config_entry.entry_id) == RETURNED
    with pytest.raises(ServiceValidationError):
        await run(hass, config_entry_id="gone")

    # A disabled entry is none to choose from.
    await hass.config_entries.async_set_disabled_by(
        dev.entry_id, ConfigEntryDisabler.USER
    )
    assert await run(hass) == RETURNED
    assert len(app.requests) == 2

    # The action is there without an app, and says so.
    await hass.config_entries.async_unload(config_entry.entry_id)
    assert hass.services.has_service(DOMAIN, "run")
    with pytest.raises(ServiceValidationError):
        await run(hass)


@pytest.mark.parametrize("state", ["stopped", "error"])
async def test_an_app_without_data_that_does_not_run(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    state: str,
) -> None:
    """The Supervisor knows whether an app that never sent data runs."""
    await start(hass, hass_client, config_entry)
    app = listening(hass, ANSWER)
    with supervisor((SLUG, "Nestbox", state)):
        assert (await refusal(hass)).translation_key == "app_not_running"
    with supervisor(("local_nestbox_dev", "Nestbox (dev)", "started")):
        assert (await refusal(hass)).translation_key == "app_not_running"
    assert app.requests == []


async def test_an_old_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An app that sends no data gets the request; its answer names no app."""
    await start(hass, hass_client, config_entry)
    app = listening(
        hass,
        ANSWER | {"app": "local_nestbox_dev", "result": "of another app"},
        ANSWER | {"app": None},
    )
    with supervisor((SLUG, "Nestbox", "started")):
        assert await run(hass, folder="anything") == RETURNED
    # Whether it runs may not be known: then it is asked too.
    assert await run(hass) == RETURNED
    assert len(app.requests) == 2


async def unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Unload the entry."""
    assert await hass.config_entries.async_unload(entry.entry_id)


async def stop(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Have Home Assistant stop."""
    hass.bus.async_fire(EVENT_HOMEASSISTANT_STOP)


@pytest.mark.parametrize("end", [unload, stop])
async def test_the_wait_ends_with_the_entry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    end: Any,
) -> None:
    """Nothing waits any more, and a late answer is nobody's."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    app = listening(hass)
    before = hass.bus.async_listeners()[EVENT_RUN_DONE]
    call = hass.async_create_task(run(hass))
    await asyncio.sleep(0)
    assert hass.bus.async_listeners()[EVENT_RUN_DONE] == before + 1
    await end(hass, config_entry)
    with pytest.raises(HomeAssistantError) as raised:
        await call
    assert raised.value.translation_key == "wait_ended"
    assert hass.bus.async_listeners().get(EVENT_RUN_DONE, 0) <= before
    app.answer(**ANSWER)
    await hass.async_block_till_done()


async def test_the_script_of_the_documentation(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A request that does not come from the action, and its answer, are left alone."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    app = listening(hass)
    call = hass.async_create_task(run(hass))
    await asyncio.sleep(0)
    hass.bus.async_fire(EVENT_RUN, {"id": "script", "folder": "entry", "prompt": "Hi"})
    app.answer(**ANSWER | {"id": "script", "result": "of the script"})
    await asyncio.sleep(0)
    assert not call.done()
    app.answer(**ANSWER | {"id": app.requests[0].data["id"]})
    assert await call == RETURNED


async def selector(hass: HomeAssistant, action: str) -> Mapping[str, Any]:
    """Return how Home Assistant shows the field folder of an action."""
    descriptions = await async_get_all_descriptions(hass)
    shown: Mapping[str, Any] = descriptions[DOMAIN][action]["fields"]["folder"]
    return shown["selector"]


async def test_the_menu_of_folders(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The folders of all apps can be chosen; a change of them is told to browsers."""
    dev = make_entry("local_nestbox_dev", "Nestbox (dev)")
    client = await start(hass, hass_client, config_entry, dev)
    actions = ("run", "get_sessions")
    for action in actions:
        assert list(await selector(hass, action)) == ["text"]
    before = (await async_get_all_descriptions(hass))[DOMAIN]["run"]

    def menu(*names: str) -> dict[str, Any]:
        return {"select": {"options": list(names), "custom_value": True}}

    registered = async_capture_events(hass, EVENT_SERVICE_REGISTERED)
    two = folders(("docs", "docs"), ("entry", "entry"))
    for _ in range(2):
        assert await post(client, two) == 200
    for action in actions:
        assert await selector(hass, action) == menu("docs", "entry")
    assert [event.data["service"] for event in registered] == list(actions)
    # All else stays as it was.
    after = (await async_get_all_descriptions(hass))[DOMAIN]["run"]
    assert after["response"] == before["response"] == {"optional": True}
    assert list(after["fields"]) == list(before["fields"])
    assert after["fields"]["timeout"]["default"] == 900
    limits = after["fields"]["timeout"]["selector"]["number"]
    assert limits.items() <= before["fields"]["timeout"]["selector"]["number"].items()
    assert after["fields"]["prompt"]["required"]

    second = {"app": {"slug": "local_nestbox_dev", "version": "0.2.3.2"}}
    one = folders(("entry", "entry"), ("lab", "lab")) | second
    assert await post(client, one) == 200
    assert await selector(hass, "run") == menu("docs", "entry", "lab")

    # What could not be read is no change, and the actions work after one.
    assert await post(client, two | {"status": None}) == 200
    assert await selector(hass, "run") == menu("docs", "entry", "lab")
    listening(hass, ANSWER)
    entry_id = config_entry.entry_id
    assert await run(hass, folder="docs", config_entry_id=entry_id) == RETURNED

    # The folders of an app that went are gone with the other's next data.
    await hass.config_entries.async_remove(entry_id)
    assert await post(client, one) == 200
    assert await selector(hass, "run") == menu("entry", "lab")

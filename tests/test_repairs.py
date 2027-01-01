"""Tests of the repairs: when each opens and closes, and what its fix does."""

import asyncio
from typing import Any
from unittest.mock import patch

from aiohasupervisor import SupervisorBadRequestError, SupervisorError
from aiohasupervisor.models import IssueType
from aiohttp.test_utils import TestClient
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_IGNORE, ConfigEntryDisabler
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service
from pytest_homeassistant.components.repairs import (
    process_repair_fix_flow,
    start_repair_fix_flow,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox import repairs as repairs_module
from custom_components.nestbox.const import CONF_SLUG, DOMAIN

from .common import (
    APP_VERSION,
    INTEGRATION_VERSION,
    NEWER,
    OLDER,
    SLUG,
    app_of,
    folders,
    load_payload,
    make_entry,
    pass_time,
    post,
    read_texts,
    start,
    supervisor,
    text,
)

DEV = "local_nestbox"
NOT_SET_UP = load_payload("payload_not_set_up")
NO_STATUS = load_payload("payload_no_status")
ONLY_ENTRY = folders(("entry", "entry"))


def login(state: str) -> dict[str, Any]:
    """Return data with this state of the sign-in."""
    payload = load_payload()
    payload["status"]["host"]["logins"][0]["state"] = state
    return payload


def refused(reason: str | None = "login_invalid", **login: str) -> dict[str, Any]:
    """Return data of a sign-in that is valid and refused for Remote Control."""
    payload = load_payload()
    status = payload["status"]
    status["host"]["logins"][0] |= login
    status["folders"][0] |= {"state": "needs_action", "reason": reason}
    event = status["events"][0]
    status["events"].append(
        event | {"id": "99", "code": "folder_needs_action", "folder": "entry"}
    )
    return payload


def repairs(hass: HomeAssistant) -> dict[str, str]:
    """Return the open repairs: the text of each, by its id without the entry's."""
    return {
        issue.issue_id.rpartition("_")[0]: issue.translation_key or ""
        for issue in ir.async_get(hass).issues.values()
        if issue.domain == DOMAIN and issue.active
    }


def issue_id(hass: HomeAssistant) -> str:
    """Return the id of the one open repair."""
    (issue,) = [
        issue for issue in ir.async_get(hass).issues.values() if issue.domain == DOMAIN
    ]
    return issue.issue_id


async def silent_for(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, minutes: int
) -> None:
    """Let the app send nothing for this long."""
    for _ in range(minutes):
        await pass_time(hass, freezer, 60)


@pytest.mark.parametrize(
    ("payload", "opened"),
    [
        (load_payload(), {}),
        (NOT_SET_UP, {"setup_unfinished": "setup_unfinished"}),
        (ONLY_ENTRY, {"no_folder": "no_folder"}),
        (login("invalid"), {"login_invalid": "login_invalid"}),
        (refused(), {"login_refused": "login_refused"}),
        ({"protocol": 2}, {"protocol": "protocol_integration"}),
        ({"protocol": 0}, {"protocol": "protocol_app"}),
    ],
)
async def test_by_the_apps_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    payload: dict[str, Any],
    opened: dict[str, str],
) -> None:
    """The data open a repair and close it; what was not read changes none."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, load_payload()) == 200
    assert repairs(hass) == {}
    answer = 426 if "app" not in payload else 200
    for _ in range(2):
        assert await post(client, {"app": {"slug": SLUG}} | payload) == answer
        assert repairs(hass) == opened

    if opened and payload.get("installed"):
        # Nestbox does not answer, or could not read it.
        assert await post(client, NO_STATUS) == 200
        unread = login("unknown")
        unread["status"]["folders"] = "unknown"
        assert await post(client, unread) == 200
        # The app stops, and may come back.
        assert await post(client, payload | {"stopping": True}) == 200
        assert repairs(hass) == opened

    assert await post(client, load_payload()) == 200
    assert repairs(hass) == {}


async def test_sign_in_is_refused(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The repair stays while Nestbox tries again, and gives way to a lost sign-in."""
    client = await start(hass, hass_client, config_entry)
    # A renewed sign-in can leave the reason behind for a moment, without an event.
    renewed = refused()
    renewed["status"]["events"].pop()
    # Another reason is not the sign-in's.
    for payload in (
        renewed,
        refused("remote_control_disabled"),
        refused(state="unknown"),
    ):
        assert await post(client, payload) == 200
        assert repairs(hass) == {}

    assert await post(client, refused()) == 200
    assert repairs(hass) == {"login_refused": "login_refused"}
    ir.async_ignore_issue(hass, DOMAIN, issue_id(hass), True)
    for reason in (None, "login_invalid"):
        assert await post(client, refused(reason)) == 200
        issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(hass))
        assert issue
        assert issue.dismissed_version

    assert await post(client, refused(state="invalid")) == 200
    assert repairs(hass) == {"login_invalid": "login_invalid"}
    assert await post(client, refused()) == 200
    assert repairs(hass) == {"login_refused": "login_refused"}
    assert await post(client, load_payload()) == 200
    assert repairs(hass) == {}


async def test_not_set_up_any_more(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Without Nestbox there is only its setup to finish."""
    client = await start(hass, hass_client, config_entry)
    payload = login("invalid")
    payload["status"]["folders"] = ONLY_ENTRY["status"]["folders"]
    assert await post(client, payload) == 200
    assert set(repairs(hass)) == {"login_invalid", "no_folder"}
    assert await post(client, NOT_SET_UP) == 200
    assert set(repairs(hass)) == {"setup_unfinished"}


async def test_app_ends_with_an_error(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An error that lasts is reported; data of the app close it."""
    with supervisor((SLUG, "Nestbox", "error")) as fake:
        client = await start(hass, hass_client, config_entry)
        assert await post(client, load_payload()) == 200
        # The first look only notes that data came, the second sees the error.
        await silent_for(hass, freezer, 11)
        assert repairs(hass) == {}
        # The time counts from the newest error on.
        fake.apps[SLUG][1] = "started"
        await silent_for(hass, freezer, 1)
        fake.apps[SLUG][1] = "error"
        await silent_for(hass, freezer, 10)
        assert repairs(hass) == {}
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"app_stopped": "app_stopped"}

        # The Supervisor opens a repair of its own.
        fake.issues = [(DEV, IssueType.BOOT_FAIL), (SLUG, IssueType.PWNED)]
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"app_stopped": "app_stopped"}
        fake.issues.append((SLUG, IssueType.BOOT_FAIL))
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {}
        fake.issues.clear()
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"app_stopped": "app_stopped"}

        assert await post(client, load_payload()) == 200
        assert repairs(hass) == {}
        await silent_for(hass, freezer, 11)
        assert repairs(hass) == {}


async def test_app_stopped_by_the_user(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A stop is the user's own; one after an error closes the repair."""
    with supervisor((SLUG, "Nestbox", "stopped")) as fake:
        client = await start(hass, hass_client, config_entry)
        assert await post(client, load_payload() | {"stopping": True}) == 200
        await silent_for(hass, freezer, 30)
        assert repairs(hass) == {}
        fake.apps[SLUG][1] = "error"
        await silent_for(hass, freezer, 11)
        assert repairs(hass) == {"app_stopped": "app_stopped"}
        fake.apps[SLUG][1] = "stopped"
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {}


async def test_app_sends_nothing(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An app that runs and sends nothing Home Assistant can use is too old."""
    with supervisor((SLUG, "Nestbox", "started")):
        client = await start(hass, hass_client, config_entry)
        await silent_for(hass, freezer, 10)
        assert repairs(hass) == {}
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"app_outdated": "app_outdated"}
        # Data in another form are a sign too, and have a repair of their own.
        for _ in range(12):
            frame = {"protocol": 2, "app": {"slug": SLUG}}
            assert await post(client, frame) == 426
            await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"protocol": "protocol_integration"}
        assert await post(client, load_payload()) == 200
        assert repairs(hass) == {}


async def test_app_is_too_old(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An app too old to send data is named with the version it needs, and soon."""
    with supervisor((SLUG, "Nestbox", "started")) as fake:
        fake.versions[SLUG] = OLDER
        client = await start(hass, hass_client, config_entry)
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"app_too_old": "app_too_old"}
        names = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(hass))
        assert names
        assert names.translation_placeholders
        assert names.translation_placeholders["version"] == OLDER
        assert names.translation_placeholders["needed"] == APP_VERSION
        # It is the one repair, however long that lasts.
        await silent_for(hass, freezer, 12)
        assert repairs(hass) == {"app_too_old": "app_too_old"}
        fake.versions.clear()
        assert await post(client, load_payload()) == 200
        assert repairs(hass) == {}


async def test_versions_in_the_data(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A side that is too old is told of, and the entities go on."""
    client = await start(hass, hass_client, config_entry)
    old_app = load_payload() | {"app": {"slug": SLUG, "version": "0.4.0"}}
    assert await post(client, old_app) == 200
    assert set(repairs(hass)) == {"app_too_old"}
    ir.async_ignore_issue(hass, DOMAIN, issue_id(hass), True)
    # The next data leave it ignored.
    assert await post(client, old_app) == 200
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(hass))
    assert issue
    assert issue.dismissed_version is not None
    assert await post(client, load_payload() | {"min_integration": "99.0.0"}) == 200
    assert set(repairs(hass)) == {"integration_too_old"}
    assert hass.states.get("sensor.nestbox_status").state == "needs_action"
    assert await post(client, load_payload()) == 200
    assert repairs(hass) == {}


async def test_files_updated_by_the_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """A restart is asked for while newer files wait for it, and no update."""
    client = await start(hass, hass_client, config_entry)
    for placed in (INTEGRATION_VERSION, OLDER, None):
        assert await post(client, of(SLUG, placed_integration=placed)) == 200
        assert repairs(hass) == {}
    newer = {"placed_integration": NEWER, "min_integration": NEWER}
    assert await post(client, of(SLUG, **newer)) == 200
    assert repairs(hass) == {"restart_needed": "restart_needed"}
    names = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(hass))
    assert names
    assert names.translation_placeholders
    assert names.translation_placeholders["version"] == INTEGRATION_VERSION
    assert names.translation_placeholders["placed"] == NEWER
    # The files are gone: the one that runs is too old again.
    assert await post(client, of(SLUG, min_integration=NEWER)) == 200
    assert set(repairs(hass)) == {"integration_too_old"}


async def test_app_is_not_installed(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """An entry without its app is reported, and nothing else any more."""
    with supervisor((DEV, "Nestbox (dev)", "started")) as fake:
        client = await start(hass, hass_client, config_entry)
        assert await post(client, login("invalid")) == 200
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"login_invalid": "login_invalid"}
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {"app_missing": "app_missing"}
        fake.apps[SLUG] = ["Nestbox", "stopped"]
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {}


async def test_no_judgement_without_the_supervisor(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Without an answer nothing is known of the app."""
    await start(hass, hass_client, config_entry)
    await silent_for(hass, freezer, 12)
    with supervisor(error=SupervisorError("down")):
        await silent_for(hass, freezer, 12)
    with supervisor((SLUG, "Nestbox", "error")) as fake:
        fake.client.resolution.info.side_effect = SupervisorError("down")
        await silent_for(hass, freezer, 12)
        assert fake.client.resolution.info.called
    assert repairs(hass) == {}


async def test_data_arrive_during_the_look(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """What the app sends counts more than what the Supervisor said before."""
    client = await start(hass, hass_client, config_entry)
    with supervisor() as fake:

        async def slow() -> list[Any]:
            assert await post(client, load_payload()) == 200
            return []

        fake.client.addons.list.side_effect = slow
        await silent_for(hass, freezer, 1)
        assert fake.client.addons.list.called
    assert repairs(hass) == {}


@pytest.mark.parametrize("ignored", [False, True])
async def test_unloaded(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    ignored: bool,
) -> None:
    """The repairs close with the entry; what the user ignores is not shown again."""
    with supervisor((SLUG, "Nestbox", "error")) as fake:
        client = await start(hass, hass_client, config_entry)
        assert await post(client, ONLY_ENTRY) == 200
        assert repairs(hass) == {"no_folder": "no_folder"}
        if ignored:
            ir.async_ignore_issue(hass, DOMAIN, issue_id(hass), True)
        await hass.config_entries.async_reload(config_entry.entry_id)
        assert bool(repairs(hass)) == ignored
        assert await post(client, ONLY_ENTRY) == 200
        issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(hass))
        assert issue
        assert bool(issue.dismissed_version) == ignored

        await hass.config_entries.async_unload(config_entry.entry_id)
        looks = fake.client.addons.list.call_count
        await silent_for(hass, freezer, 20)
        assert fake.client.addons.list.call_count == looks
        await hass.config_entries.async_remove(config_entry.entry_id)
        assert repairs(hass) == {}


def of(slug: str, **fields: Any) -> dict[str, Any]:
    """Return the data of this app."""
    return load_payload() | {"app": app_of(slug)} | fields


async def test_other_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An app beside the entry's own is reported while it runs without one."""
    client = await start(hass, hass_client, config_entry)
    other = {f"other_app_{DEV.rpartition('_')[0]}": "other_app"}
    assert await post(client, of(DEV)) == 409
    assert await post(client, of(SLUG)) == 200
    assert repairs(hass) == other
    # It stops.
    assert await post(client, of(DEV, stopping=True)) == 409
    assert repairs(hass) == {}
    # What the user ignores stays ignored over that.
    assert await post(client, of(DEV)) == 409
    ir.async_ignore_issue(hass, DOMAIN, issue_id(hass), True)
    for fields in ({"stopping": True}, {}):
        assert await post(client, of(DEV, **fields)) == 409
        issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(hass))
        assert issue
        assert issue.dismissed_version
    # It has an entry.
    make_entry(DEV).add_to_hass(hass)
    assert await post(client, of(DEV)) == 503
    assert repairs(hass) == {}


@pytest.mark.parametrize(
    "how",
    [{"disabled_by": ConfigEntryDisabler.USER}, {"source": SOURCE_IGNORE}],
)
async def test_other_app_the_user_decided_on(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    how: dict[str, Any],
) -> None:
    """An app whose entry is disabled, or whose offer is ignored, is no news."""
    client = await start(hass, hass_client, config_entry)
    make_entry(DEV, **how).add_to_hass(hass)
    assert await post(client, of(DEV)) == 409
    assert repairs(hass) == {}


async def test_other_app_goes_with_the_last_entry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Without an entry the app's own offer of the setup is there again."""
    client = await start(hass, hass_client, config_entry)
    assert await post(client, of(DEV)) == 409
    assert repairs(hass)
    await hass.config_entries.async_remove(config_entry.entry_id)
    assert await post(client, of(DEV)) == 404
    assert repairs(hass) == {}


async def test_protocol_of_other_apps(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The form of the data is reported for the entry's own app, once it is loaded."""
    client = await start(hass, hass_client, config_entry)
    for app in ({"slug": DEV}, {}, None):
        assert await post(client, {"protocol": 2, "app": app}) == 426
    await hass.config_entries.async_unload(config_entry.entry_id)
    assert await post(client, {"protocol": 2, "app": {"slug": SLUG}}) == 426
    assert repairs(hass) == {}


# --- the fixes


async def wait_for_repair(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, repair: str
) -> None:
    """Wait for the repair of an app that is stopped or missing."""
    assert await async_setup_component(hass, "repairs", {})
    await silent_for(hass, freezer, 11)
    assert set(repairs(hass)) == {repair}


async def end_of_work(
    hass: HomeAssistant, client: TestClient, flow_id: str
) -> dict[str, Any]:
    """Return what a dialog shows once its work has ended."""
    await hass.async_block_till_done(wait_background_tasks=True)
    response = await client.get(f"/api/repairs/issues/fix/{flow_id}")
    result: dict[str, Any] = await response.json()
    return result


@pytest.mark.parametrize(
    ("error", "kind", "ending", "left"),
    [
        (None, "create_entry", "was started and runs", {}),
        (
            SupervisorBadRequestError("no port"),
            "abort",
            "The reason:\n\nno port",
            {"app_stopped": "app_stopped"},
        ),
        (
            SupervisorError("down"),
            "abort",
            "did not answer",
            {"app_stopped": "app_stopped"},
        ),
    ],
)
async def test_fix_of_a_stopped_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    error: Exception | None,
    kind: str,
    ending: str,
    left: dict[str, str],
) -> None:
    """It asks, starts the app, and says how that ended."""
    with supervisor((SLUG, "Nestbox", "error")) as fake:
        client = await start(hass, hass_client, config_entry)
        await wait_for_repair(hass, freezer, "app_stopped")
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
        assert flow["type"] == "form"
        assert "ended with an error" in text(flow, repair="app_stopped")
        fake.start.assert_not_called()

        if error:
            fake.start.side_effect = error
        if ending == "did not answer":
            fake.client.addons.list.side_effect = error
        fake.may_start.clear()
        flow = await process_repair_fix_flow(client, flow["flow_id"], {})
        assert flow["type"] == "progress"
        assert text(flow, repair="app_stopped")
        if error is None:
            response = await client.get(f"/api/repairs/issues/fix/{flow['flow_id']}")
            assert (await response.json())["type"] == "progress"
        fake.may_start.set()
        flow = await end_of_work(hass, client, flow["flow_id"])
        fake.start.assert_awaited_once_with(SLUG)
    assert flow["type"] == kind
    assert ending in text(flow, repair="app_stopped")
    assert repairs(hass) == left


@pytest.mark.parametrize(
    ("errors", "upgrades"),
    [(None, False), ("Invalid config for 'light'", False), (None, True)],
)
async def test_restart_from_the_repair(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    errors: str | None,
    upgrades: bool,
) -> None:
    """Restart asks, then restarts; not where Home Assistant would refuse it."""
    client = await start(hass, hass_client, config_entry)
    assert await async_setup_component(hass, "repairs", {})
    restarts = async_mock_service(hass, "homeassistant", "restart")
    assert await post(client, of(SLUG, placed_integration=NEWER)) == 200
    flow = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
    assert flow["type"] == "form"
    shown = text(flow, repair="restart_needed")
    assert INTEGRATION_VERSION in shown
    assert NEWER in shown
    # The page read again restarts nothing.
    response = await client.get(f"/api/repairs/issues/fix/{flow['flow_id']}")
    assert (await response.json())["type"] == "form"
    assert restarts == []
    with (
        patch.object(repairs_module, "async_check_ha_config_file", return_value=errors),
        patch.object(
            repairs_module, "async_migration_in_progress", return_value=upgrades
        ),
    ):
        flow = await process_repair_fix_flow(client, flow["flow_id"], {})
    await hass.async_block_till_done()
    ending = text(flow, repair="restart_needed")
    if errors or upgrades:
        assert flow["type"] == "abort"
        assert (errors or "database") in ending
        assert restarts == []
        assert set(repairs(hass)) == {"restart_needed"}
    else:
        assert flow["type"] == "create_entry"
        assert len(restarts) == 1


@pytest.mark.parametrize("error", [None, "no space left"])
async def test_update_from_the_repair(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    error: str | None,
) -> None:
    """Update installs the newest version, also when the dialog is closed meanwhile."""
    goes_on = asyncio.Event()

    async def update(slug: str, _options: Any) -> None:
        await goes_on.wait()
        if error:
            raise SupervisorError(error)
        await fake._update(slug)

    with supervisor((SLUG, "Nestbox", "started")) as fake:
        fake.versions[SLUG] = OLDER
        fake.local[SLUG] = ("Nestbox", APP_VERSION)
        client = await start(hass, hass_client, config_entry)
        assert await async_setup_component(hass, "repairs", {})
        read = async_mock_service(hass, "homeassistant", "update_entity")
        offered = er.async_get(hass).async_get_or_create(
            "update", "hassio", f"{SLUG}_version_latest"
        )
        old = {**load_payload(), "app": {"slug": SLUG, "version": OLDER}}
        assert await post(client, old) == 200
        closed = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
        shown = text(flow, repair="app_too_old")
        assert OLDER in shown
        assert APP_VERSION in shown
        fake.update.assert_not_awaited()
        fake.update.side_effect = update
        # Two dialogs share the work, and one is closed.
        closed = await process_repair_fix_flow(client, closed["flow_id"], {})
        assert closed["type"] == "progress"
        flow = await process_repair_fix_flow(client, flow["flow_id"], {})
        assert text(flow, repair="app_too_old")
        await client.delete(f"/api/repairs/issues/fix/{closed['flow_id']}")
        goes_on.set()
        flow = await end_of_work(hass, client, flow["flow_id"])
        fake.update.assert_awaited_once()
    ending = text(flow, repair="app_too_old")
    if error:
        assert flow["type"] == "abort"
        assert error in ending
        assert read == []
        assert set(repairs(hass)) == {"app_too_old"}
    else:
        assert flow["type"] == "create_entry"
        assert fake.versions[SLUG] == APP_VERSION
        assert [call.data["entity_id"] for call in read] == [[offered.entity_id]]
        assert repairs(hass) == {}


async def test_how_to_install_the_app_again(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The dialog shows the steps; the repair stays until the app is there."""
    with supervisor() as fake:
        client = await start(hass, hass_client, config_entry)
        await wait_for_repair(hass, freezer, "app_missing")
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
        assert flow["type"] == "menu"
        assert flow["menu_options"] == ["install", "remove"]
        assert text(flow, repair="app_missing")

        choice = {"next_step_id": "install"}
        flow = await process_repair_fix_flow(client, flow["flow_id"], choice)
        assert flow["type"] == "abort"
        for language in ("en",):
            shown = text(flow, language, repair="app_missing")
            assert "](https://my.home-assistant.io/redirect/supervisor_addon/" in shown
            assert f"](/app/{SLUG})" in shown
        assert set(repairs(hass)) == {"app_missing"}

        fake.apps[SLUG] = ["Nestbox", "stopped"]
        await silent_for(hass, freezer, 1)
        assert repairs(hass) == {}
        fake.start.assert_not_called()


async def test_no_look_during_the_work(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """While the app is being started it is not judged."""
    with supervisor() as fake:
        await start(hass, hass_client, config_entry)
        with pytest.MonkeyPatch.context() as patched:
            patched.setattr(
                "custom_components.nestbox.issues.async_get_work", lambda *_: True
            )
            await silent_for(hass, freezer, 3)
        assert not fake.client.addons.list.called
        assert repairs(hass) == {}


@pytest.mark.parametrize("slug", [SLUG, DEV])
async def test_fix_removes_the_entry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
    slug: str,
) -> None:
    """The entry goes once the user agrees; only the published app has the steps."""
    entry = make_entry(slug)
    with supervisor() as fake:
        client = await start(hass, hass_client, entry)
        await wait_for_repair(hass, freezer, "app_missing")
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
        if slug == SLUG:
            flow = await process_repair_fix_flow(
                client, flow["flow_id"], {"next_step_id": "remove"}
            )
        assert flow["type"] == "form"
        assert slug in text(flow, repair="app_missing")
        assert hass.config_entries.async_entries(DOMAIN) == [entry]
        flow = await process_repair_fix_flow(client, flow["flow_id"], {})
        fake.start.assert_not_called()
    assert flow["type"] == "create_entry"
    assert "was removed" in text(flow, repair="app_missing")
    assert hass.config_entries.async_entries(DOMAIN) == []
    assert repairs(hass) == {}


async def test_fix_adds_the_other_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The other app gets its entry once the user agrees, however it got there."""
    client = await start(hass, hass_client, config_entry)
    assert await async_setup_component(hass, "repairs", {})
    with supervisor((SLUG, "Nestbox", "started"), (DEV, "Nestbox (dev)", "started")):
        assert await post(client, of(DEV)) == 409
        first, second = [
            await start_repair_fix_flow(client, DOMAIN, issue_id(hass)) for _ in "ab"
        ]
        assert first["menu_options"] == ["confirm", "ignore"]
        assert DEV in text(first, repair="other_app")
        assert len(hass.config_entries.async_entries(DOMAIN)) == 1
        for flow in (first, second):
            choice = {"next_step_id": "confirm"}
            ended = await process_repair_fix_flow(client, flow["flow_id"], choice)
            assert ended["type"] == "create_entry"
            assert "has an entry now" in text(ended, repair="other_app")
    entries = hass.config_entries.async_entries(DOMAIN)
    assert [(entry.title, entry.data[CONF_SLUG]) for entry in entries] == [
        ("Nestbox", SLUG),
        ("Nestbox (dev)", DEV),
    ]
    assert repairs(hass) == {}
    assert await post(client, of(DEV)) == 200


@pytest.mark.parametrize("apps", [[], [(DEV, "Nestbox (dev)", "stopped")]])
async def test_other_app_is_gone(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    apps: list[tuple[str, str, str]],
) -> None:
    """An app that does not run gets no entry, and the dialog says so."""
    client = await start(hass, hass_client, config_entry)
    assert await async_setup_component(hass, "repairs", {})
    assert await post(client, of(DEV)) == 409
    with supervisor(*apps):
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
        choice = {"next_step_id": "confirm"}
        flow = await process_repair_fix_flow(client, flow["flow_id"], choice)
    assert flow["type"] == "abort"
    assert "got no entry" in text(flow, repair="other_app")
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1
    assert repairs(hass)


async def test_other_app_is_ignored(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The dialog can hide the repair, which then stays hidden."""
    client = await start(hass, hass_client, config_entry)
    assert await async_setup_component(hass, "repairs", {})
    assert await post(client, of(DEV)) == 409
    flow = await start_repair_fix_flow(client, DOMAIN, issue_id(hass))
    choice = {"next_step_id": "ignore"}
    flow = await process_repair_fix_flow(client, flow["flow_id"], choice)
    assert flow["type"] == "abort"
    assert "is ignored" in text(flow, repair="other_app")
    assert await post(client, of(DEV)) == 409
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(hass))
    assert issue
    assert issue.dismissed_version
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_texts(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Every repair has its texts, and names what they name."""
    client = await start(hass, hass_client, config_entry)
    seen = {}

    def note() -> None:
        for issue in ir.async_get(hass).issues.values():
            if issue.domain == DOMAIN:
                assert issue.translation_key
                seen[issue.translation_key] = issue

    for payload in (
        NOT_SET_UP,
        ONLY_ENTRY,
        login("invalid"),
        refused(),
        {"protocol": 2, "app": {"slug": SLUG}},
        {"protocol": 0, "app": {"slug": SLUG}},
        of(SLUG, min_integration="99.0.0"),
        of(SLUG, placed_integration="99.0.0"),
        {**load_payload(), "app": {"slug": SLUG, "version": "0.4.0"}},
        of(DEV),
    ):
        await post(client, payload)
        note()
    for state in ("error", "started"):
        with supervisor((SLUG, "Nestbox", state)):
            await silent_for(hass, freezer, 12)
        note()
    with supervisor():
        await silent_for(hass, freezer, 1)
    note()
    for language in ("en",):
        texts = read_texts(language)["issues"]
        # The repairs of further accounts are seen in test_accounts.py.
        assert set(texts) == set(seen) | {
            "account_changed",
            "account_not_updated",
            "accounts_left",
        }
        for key, issue in seen.items():
            names = issue.translation_placeholders or {}
            assert texts[key]["title"].format(**names)
            assert ("fix_flow" in texts[key]) == issue.is_fixable
            if not issue.is_fixable:
                assert texts[key]["description"].format(**names)

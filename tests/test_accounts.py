"""Tests of further accounts: adding one, its updates, and the question when the first app goes."""

import asyncio
from pathlib import Path
import re
from typing import Any
from unittest.mock import patch

from aiohasupervisor import SupervisorError
from aiohttp.test_utils import TestClient
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.frontend import (
    DATA_PANELS,
    async_register_built_in_panel,
    async_remove_panel,
)
from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_mock_service
from pytest_homeassistant.components.repairs import (
    process_repair_fix_flow,
    start_repair_fix_flow,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox import accounts, config_flow
from custom_components.nestbox.accounts import ACCOUNTS_LEFT, CHANGED, NOT_UPDATED
from custom_components.nestbox.app import account_title
from custom_components.nestbox.const import (
    CONF_SESSION_TITLES,
    CONF_SIDEBAR_ACCOUNT,
    DOMAIN,
    ID_PREFIX,
    NAME,
    RESERVED_NAMES,
    SHARE_FOLDER,
)

from .common import (
    APP_VERSION,
    NEWER,
    OLDER,
    SLUG,
    URL,
    FakeSupervisor,
    account_entry,
    account_slug,
    app_of,
    load_payload,
    of_account,
    pass_time,
    read_texts,
    start,
    supervisor,
    text,
)

USER = account_slug("user")
HOME = account_slug("home")
# What the first app calls the files' folder: the slug without the Supervisor's "local_".
USER_FILES = USER.removeprefix("local_")
FIRST = (SLUG, NAME, "started")
LOOK = accounts.WATCH_EVERY.total_seconds()
COPIES = Path(__file__).parents[1] / "nestbox/rootfs/opt/nestbox/copies.sh"


def running(slug: str, account: str) -> tuple[str, str, str]:
    """Return an installed account's app that runs, as the fake Supervisor takes it."""
    return (slug, account_title(account), "started")


def first_data(*copies: dict[str, str], can_add: bool = True) -> dict[str, Any]:
    """Return the first app's data, with the accounts it can add and their files."""
    return load_payload() | {
        "app": app_of(SLUG, account=""),
        "accounts": {"can_add": can_add, "copies": list(copies)},
    }


def user_files(version: str = APP_VERSION, files: str = "unchanged") -> dict[str, str]:
    """Return the files of account user's app, as the first app lists them."""
    return {"name": "user", "slug": USER_FILES, "files": files, "version": version}


async def answer(client: TestClient, payload: dict[str, Any]) -> dict[str, Any]:
    """Send data as the first app does; return the integration's answer."""
    response = await client.post(URL, json=payload)
    assert response.status == 200
    body: dict[str, Any] = await response.json()
    return body


async def go_on(
    hass: HomeAssistant, result: ConfigFlowResult, user_input: dict[str, Any] | None
) -> ConfigFlowResult:
    """Submit the page the flow shows."""
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


async def to_notes(hass: HomeAssistant) -> ConfigFlowResult:
    """Open the setup, which goes to a new account when every app is set up."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "add_account"
    for name, error in (
        ("User", "name_form"),
        (sorted(RESERVED_NAMES)[0], "name_reserved"),
        ("", "name_form"),
    ):
        result = await go_on(hass, result, {"account": name})
        assert result["errors"] == {"account": error}
        assert read_texts()["config"]["error"][error]
    result = await go_on(hass, result, {"account": "user"})
    assert result["step_id"] == "account_notes"
    shown = text(result)
    for name in (
        account_title("user"),
        USER,
        f"/addons/{USER_FILES}",
        f"{SHARE_FOLDER}-user",
        f"`*.{ID_PREFIX}user_*`",
    ):
        assert name in shown
    result = await go_on(hass, result, {"understood": False})
    assert result["errors"] == {"base": "not_understood"}
    return result


async def test_the_shared_folder_is_there(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    tmp_path: Path,
) -> None:
    """A name whose shared folder exists is refused under its field, before the notes."""
    shared = tmp_path / "nestbox"
    taken = tmp_path / "nestbox-user"
    taken.mkdir()
    with supervisor(FIRST), patch.object(config_flow, "SHARE_FOLDER", str(shared)):
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await go_on(hass, result, {"account": "user"})
        assert result["step_id"] == "add_account"
        assert result["errors"] == {"account": "folder_there"}
        message = read_texts()["config"]["error"]["folder_there"]
        assert str(taken) in message.format(**result["description_placeholders"])
        result = await go_on(hass, result, {"account": "home"})
        assert result["step_id"] == "account_notes"


async def place(
    hass: HomeAssistant, client: TestClient, status: str = "ok", message: str = ""
) -> None:
    """Let the first app do the request, and what follows run to its end."""
    await send_result(client, status, message)
    await hass.async_block_till_done(wait_background_tasks=True)


async def send_result(
    client: TestClient, status: str = "ok", message: str = ""
) -> None:
    """Let the first app hear the request in its answer and send its result."""
    (request,) = (await answer(client, first_data()))["requests"]
    assert request["op"] == "add_account"
    assert request["account"] == "user"
    done = {
        "id": request["id"],
        "status": status,
        "message": message,
        "slug": USER_FILES if status == "ok" else None,
    }
    await answer(client, first_data() | {"requests_done": [done]})


async def test_add_an_account(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The name, the notes, the files, the install, the start, and the entry."""
    with supervisor(FIRST) as fake:
        fake.local[USER] = (account_title("user"), APP_VERSION)
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await to_notes(hass)
        result = await go_on(hass, result, {"understood": True})
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        assert account_title("user") in text(result)
        await place(hass, client)
        fake.reload.assert_awaited_once()
        fake.install.assert_awaited_once_with(USER)
        # Home Assistant goes on by itself once the work ends; the user then goes on.
        result = await go_on(hass, result, None)
        # The new app does not run yet: it is started.
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        await hass.async_block_till_done(wait_background_tasks=True)
        result = await go_on(hass, result, None)
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["title"] == account_title("user")
        assert result["result"].unique_id == USER
        assert result["description"] == "account"
        assert f"](/app/{USER})" in text(result)
        fake.start.assert_awaited_once_with(USER)


def test_reserved_names_are_the_apps() -> None:
    """The first app refuses the same names, from a list of its own."""
    lists = re.findall(r'^reserved="(.*)"$', COPIES.read_text("utf-8"), re.MULTILINE)
    names = " ".join(lists).replace("$reserved", "").split()
    assert sorted(names) == sorted(RESERVED_NAMES)


@pytest.mark.parametrize("during_install", [False, True])
async def test_the_page_is_closed_meanwhile(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    during_install: bool,
) -> None:
    """The app is installed all the same, as the page says."""
    installing, goes_on = asyncio.Event(), asyncio.Event()

    async def install(slug: str) -> None:
        installing.set()
        await goes_on.wait()
        await fake._install(slug)

    with supervisor(FIRST) as fake:
        fake.local[USER] = (account_title("user"), APP_VERSION)
        fake.install.side_effect = install
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await go_on(hass, await to_notes(hass), {"understood": True})
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        if during_install:
            await send_result(client)
            await installing.wait()
        hass.config_entries.flow.async_abort(result["flow_id"])
        await asyncio.sleep(0)
        if not during_install:
            await send_result(client)
        goes_on.set()
        await hass.async_block_till_done(wait_background_tasks=True)
        fake.install.assert_called_once_with(USER)
        assert USER in fake.apps


async def test_added_again_after_a_failed_install(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The files placed before are no obstacle to the same name."""
    why = "the Supervisor's own reason"
    with supervisor(FIRST) as fake:
        fake.local[USER] = (account_title("user"), APP_VERSION)
        fake.install.side_effect = SupervisorError(why)
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await go_on(hass, await to_notes(hass), {"understood": True})
        await place(hass, client)
        result = await go_on(hass, result, None)
        assert result["reason"] == "add_failed"
        assert why in text(result)
        fake.install.side_effect = fake._install
        await answer(client, first_data(user_files()))
        result = await go_on(hass, await to_notes(hass), {"understood": True})
        await place(hass, client)
        assert USER in fake.apps


async def test_the_name_in_the_sidebar(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app's own title by default; with the option the account's, also when shown anew."""

    def show() -> None:
        async_register_built_in_panel(
            hass, "app", NAME, "mdi:feather", frontend_url_path=USER, update=True
        )

    def title() -> str | None:
        return hass.data[DATA_PANELS][USER].sidebar_title

    entry = account_entry("user")
    show()
    await start(hass, hass_client, config_entry, entry)
    assert title() == NAME
    options = hass.config_entries.options
    # The first app has no such option.
    form = await options.async_init(config_entry.entry_id)
    assert set(form["data_schema"]({})) == {CONF_SESSION_TITLES}
    texts = read_texts()["options"]["step"]["init"]
    for wanted in (True, False):
        form = await options.async_init(entry.entry_id)
        chosen = form["data_schema"]({})
        assert chosen == {CONF_SESSION_TITLES: True, CONF_SIDEBAR_ACCOUNT: not wanted}
        assert set(chosen) == set(texts["data"]) == set(texts["data_description"])
        about = texts["data_description"][CONF_SIDEBAR_ACCOUNT]
        assert account_title("user") in about.format(**form["description_placeholders"])
        await options.async_configure(
            form["flow_id"], chosen | {CONF_SIDEBAR_ACCOUNT: wanted}
        )
        await hass.async_block_till_done()
        assert title() == (account_title("user") if wanted else NAME)
        # Home Assistant registers the panel again, as when it is shown in the sidebar.
        show()
        assert title() == (account_title("user") if wanted else NAME)
    # Not in the sidebar at all.
    async_remove_panel(hass, USER)
    hass.config_entries.async_update_entry(entry, options={CONF_SIDEBAR_ACCOUNT: True})
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert USER not in hass.data[DATA_PANELS]


async def test_the_entry_of_a_removed_app_is_left(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Its name is refused under the field, with what to do."""
    with supervisor(FIRST):
        client = await start(hass, hass_client, config_entry, account_entry("user"))
        await answer(client, first_data(user_files()))
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await go_on(hass, result, {"account": "user"})
        assert result["errors"] == {"account": "entry_left"}
        assert read_texts()["config"]["error"]["entry_left"]


async def test_the_first_entry_is_unloaded_meanwhile(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Who can no longer hear the first app ends the setup with a reason."""
    with supervisor(FIRST) as fake:
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await go_on(hass, await to_notes(hass), {"understood": True})
        assert await hass.config_entries.async_unload(config_entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        result = await go_on(hass, result, None)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "add_failed"
        fake.install.assert_not_awaited()


@pytest.mark.parametrize(
    ("change", "repair"),
    [
        ({"placed_integration": NEWER}, "restart_needed"),
        ({"min_integration": NEWER}, "integration_too_old"),
        ({"version": OLDER}, "app_too_old"),
        ({"protocol": 99}, "protocol_integration"),
    ],
)
async def test_one_repair_for_all_accounts(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    change: dict[str, Any],
    repair: str,
) -> None:
    """What is about versions is told by the first app; without it, by the account's."""
    of_first = load_payload()
    of_user = of_account(load_payload(), "user")
    for payload in (of_first, of_user):
        (payload["app"] if "version" in change else payload).update(change)

    def told_by() -> list[str | None]:
        return [
            issue.config_entry_id
            for issue in ir.async_get(hass).issues.values()
            if issue.domain == DOMAIN and issue.translation_key == repair
        ]

    entry = account_entry("user")
    client = await start(hass, hass_client, config_entry, entry)
    for payload in (of_first, of_user):
        await client.post(URL, json=payload)
    assert told_by() == [config_entry.entry_id]
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await client.post(URL, json=of_user)
    assert told_by() == [entry.entry_id]


async def test_the_device_of_an_account(
    hass: HomeAssistant, hass_client: ClientSessionGenerator
) -> None:
    """The device is named as the app, with a model beside the manufacturer."""
    entry = account_entry("user")
    client = await start(hass, hass_client, entry)
    await answer(client, of_account(load_payload(), "user"))
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, USER), entry.entry_id
    )
    assert device is not None
    assert device.name == account_title("user")
    assert (device.model, device.manufacturer) == (NAME, "KitSprout")


async def test_the_first_app_refuses_the_name(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The first app's reason ends the setup; nothing is installed."""
    reason = "the first app's own reason"
    with supervisor(FIRST) as fake:
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await go_on(hass, await to_notes(hass), {"understood": True})
        await place(hass, client, "error", reason)
        result = await go_on(hass, result, None)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "add_failed"
        assert reason in text(result)
        fake.install.assert_not_awaited()


async def test_the_app_is_not_there_after_its_install(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An install the Supervisor answers but does not list ends the setup with why."""
    with supervisor(FIRST) as fake:
        fake.install.side_effect = None
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await go_on(hass, await to_notes(hass), {"understood": True})
        await place(hass, client)
        result = await go_on(hass, result, None)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "add_failed"
        assert text(result)
        fake.start.assert_not_awaited()


async def test_no_account_without_a_first_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """An app that cannot add accounts offers none: the setup is as before."""
    with supervisor(FIRST):
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data(can_add=False))
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "already_configured"


async def test_a_choice_while_an_app_has_no_entry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """With an app not set up yet, the user chooses between it and a new account."""
    with supervisor(FIRST, running(USER, "user")):
        client = await start(hass, hass_client, config_entry)
        await answer(client, first_data())
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.MENU
        assert result["menu_options"] == ["set_up", "add_account"]
        result = await go_on(hass, result, {"next_step_id": "add_account"})
        result = await go_on(hass, result, {"account": "user"})
        assert result["errors"] == {"account": "name_taken"}


async def updated(
    hass: HomeAssistant, client: TestClient, fake: FakeSupervisor, files: dict[str, str]
) -> None:
    """Send the first app's data with the files of user's app; let the update run."""
    fake.local[USER] = (account_title("user"), files["version"])
    await answer(client, first_data(files))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_an_account_follows_the_first_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """New files of an older app are installed; a failure is a repair, tried again."""
    issue_id = f"{NOT_UPDATED}_{USER}"
    why = "the Supervisor's own reason"
    with supervisor(FIRST, running(USER, "user")) as fake:
        fake.versions[USER] = OLDER
        client = await start(hass, hass_client, config_entry)
        offered = er.async_get(hass).async_get_or_create(
            "update", "hassio", f"{USER}_version_latest"
        )
        read = async_mock_service(hass, "homeassistant", "update_entity")
        assert await async_setup_component(hass, "repairs", {})
        # Files changed by hand are left alone, and a repair says so.
        await updated(hass, client, fake, user_files(OLDER, files="changed"))
        fake.update.assert_not_awaited()
        issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
        assert issue is not None
        assert issue.translation_placeholders is not None
        assert issue.translation_key == CHANGED
        assert not issue.is_fixable
        shown = read_texts()["issues"][CHANGED]["description"].format(
            **issue.translation_placeholders
        )
        assert APP_VERSION in shown
        assert USER_FILES in shown
        fake.update.side_effect = SupervisorError(why)
        await updated(hass, client, fake, user_files())
        fake.update.assert_awaited_once()
        issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
        assert issue is not None
        assert issue.translation_key == NOT_UPDATED
        assert issue.is_fixable
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id)
        shown = text(flow, repair=NOT_UPDATED)
        assert OLDER in shown
        assert why in shown
        # The same files again within the hour: not tried again.
        await updated(hass, client, fake, user_files())
        assert fake.update.await_count == 1
        # Try again, and it fails again: the repair stays, with the reason of now.
        fake.update.side_effect = SupervisorError("another reason")
        flow = await tried_again(hass, client, flow["flow_id"])
        assert flow["type"] == "abort"
        assert "another reason" in text(flow, repair=NOT_UPDATED)
        assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
        fake.update.side_effect = fake._update
        # An hour later (the test's own login would not last that long).
        with patch.object(accounts, "FOLLOW_EVERY", 0):
            await updated(hass, client, fake, user_files())
        assert fake.versions[USER] == APP_VERSION
        # Home Assistant reads the version at once, so the update is offered no more.
        assert [call.data["entity_id"] for call in read] == [[offered.entity_id]]
        assert not ir.async_get(hass).async_get_issue(DOMAIN, issue_id)


async def tried_again(
    hass: HomeAssistant, client: TestClient, flow_id: str
) -> dict[str, Any]:
    """Select Try again; return what the dialog shows at the end."""
    flow = await process_repair_fix_flow(client, flow_id, {})
    assert flow["type"] == "progress"
    assert text(flow, repair=NOT_UPDATED)
    await hass.async_block_till_done(wait_background_tasks=True)
    response = await client.get(f"/api/repairs/issues/fix/{flow_id}")
    result: dict[str, Any] = await response.json()
    return result


async def test_an_account_is_updated_from_its_repair(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """Try again updates the app at once; it needs the first app's entry."""
    issue_id = f"{NOT_UPDATED}_{USER}"
    with supervisor(FIRST, running(USER, "user")) as fake:
        fake.versions[USER] = OLDER
        client = await start(hass, hass_client, config_entry)
        assert await async_setup_component(hass, "repairs", {})
        fake.update.side_effect = SupervisorError("no space")
        await updated(hass, client, fake, user_files())
        late = await start_repair_fix_flow(client, DOMAIN, issue_id)
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id)
        fake.update.side_effect = fake._update
        flow = await tried_again(hass, client, flow["flow_id"])
        assert flow["type"] == "create_entry"
        assert text(flow, repair=NOT_UPDATED)
        assert fake.versions[USER] == APP_VERSION
        assert not ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
        # The page read again begins nothing.
        response = await client.get(f"/api/repairs/issues/fix/{late['flow_id']}")
        assert (await response.json())["type"] == "form"
        assert await hass.config_entries.async_unload(config_entry.entry_id)
        flow = await process_repair_fix_flow(client, late["flow_id"], {})
        assert flow["reason"] == "not_loaded"
        assert text(flow, repair=NOT_UPDATED)


@pytest.mark.parametrize("meanwhile", ["reloaded", "reloaded before", "silent"])
async def test_try_again_is_not_told_as_done(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
    meanwhile: str,
) -> None:
    """An entry reloaded before or meanwhile, or a silent Supervisor, is no update."""
    issue_id = f"{NOT_UPDATED}_{USER}"
    begun = asyncio.Event()

    async def update(_slug: str, _options: Any) -> None:
        begun.set()
        await asyncio.Event().wait()

    with supervisor(FIRST, running(USER, "user")) as fake:
        fake.versions[USER] = OLDER
        client = await start(hass, hass_client, config_entry)
        assert await async_setup_component(hass, "repairs", {})
        fake.update.side_effect = SupervisorError("no space")
        await updated(hass, client, fake, user_files())
        flow = await start_repair_fix_flow(client, DOMAIN, issue_id)
        if meanwhile == "silent":
            fake.client.addons.list.side_effect = SupervisorError("down")
            flow = await tried_again(hass, client, flow["flow_id"])
            assert flow["reason"] == "update_failed"
            assert "did not answer" in text(flow, repair=NOT_UPDATED)
            assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
            return
        fake.update.side_effect = update
        if meanwhile == "reloaded before":
            # The app has sent nothing since, so there are no files to compare.
            assert await hass.config_entries.async_reload(config_entry.entry_id)
            flow = await tried_again(hass, client, flow["flow_id"])
            assert flow["reason"] == "not_loaded"
            assert fake.versions[USER] == OLDER
            return
        flow = await process_repair_fix_flow(client, flow["flow_id"], {})
        await begun.wait()
        assert await hass.config_entries.async_reload(config_entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
        response = await client.get(f"/api/repairs/issues/fix/{flow['flow_id']}")
        flow = await response.json()
        assert flow["reason"] == "not_loaded"
        assert fake.versions[USER] == OLDER


async def test_accounts_left_without_the_first_app(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """One question for all accounts; none while the first app is being installed."""
    both = f"{account_title('user')} and {account_title('home')}"
    with supervisor(running(USER, "user"), running(HOME, "home")) as fake:
        client = await start(
            hass, hass_client, account_entry("user"), account_entry("home")
        )
        assert await async_setup_component(hass, "repairs", {})
        fake.jobs = [SLUG]
        await pass_time(hass, freezer, LOOK)
        assert not ir.async_get(hass).async_get_issue(DOMAIN, ACCOUNTS_LEFT)
        fake.jobs = []
        await pass_time(hass, freezer, LOOK)
        issue = ir.async_get(hass).async_get_issue(DOMAIN, ACCOUNTS_LEFT)
        assert issue is not None
        assert issue.translation_placeholders == {"apps": both}
        flow = await start_repair_fix_flow(client, DOMAIN, ACCOUNTS_LEFT)
        assert flow["menu_options"] == ["remove", "keep"]
        assert both in text(flow, repair=ACCOUNTS_LEFT)
        flow = await process_repair_fix_flow(
            client, flow["flow_id"], {"next_step_id": "remove"}
        )
        assert flow["type"] == "create_entry"
        assert both in text(flow, repair=ACCOUNTS_LEFT)
        assert fake.apps == {}
        assert not ir.async_get(hass).async_get_issue(DOMAIN, ACCOUNTS_LEFT)


async def test_keep_the_accounts_until_the_first_app_is_back(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Keep asks no more; the first app's return closes the question; a late Remove does nothing."""
    with supervisor(running(USER, "user")) as fake:
        client = await start(hass, hass_client, account_entry("user"))
        assert await async_setup_component(hass, "repairs", {})
        await pass_time(hass, freezer, LOOK)
        late = await start_repair_fix_flow(client, DOMAIN, ACCOUNTS_LEFT)
        flow = await start_repair_fix_flow(client, DOMAIN, ACCOUNTS_LEFT)
        flow = await process_repair_fix_flow(
            client, flow["flow_id"], {"next_step_id": "keep"}
        )
        assert flow["reason"] == "kept"
        issue = ir.async_get(hass).async_get_issue(DOMAIN, ACCOUNTS_LEFT)
        assert issue is not None
        assert issue.dismissed_version is not None
        fake.apps[SLUG] = [NAME, "started"]
        flow = await process_repair_fix_flow(
            client, late["flow_id"], {"next_step_id": "remove"}
        )
        assert flow["reason"] == "nestbox_back"
        assert USER in fake.apps
        fake.uninstall.assert_not_awaited()
        await pass_time(hass, freezer, LOOK)
        assert not ir.async_get(hass).async_get_issue(DOMAIN, ACCOUNTS_LEFT)

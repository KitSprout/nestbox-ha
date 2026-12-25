"""Tests of the setup."""

import asyncio
import gc
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohasupervisor import SupervisorError
from aiohasupervisor.models import AddonsOptions, StoreAddRepository
from homeassistant.components.hassio.discovery import (
    HassIODiscovery,
    async_setup_discovery_view,
)
from homeassistant.config_entries import (
    SOURCE_HASSIO,
    SOURCE_IGNORE,
    SOURCE_USER,
    ConfigFlowResult,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.hassio import HassioServiceInfo
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.nestbox.const import DOMAIN

from .common import SLUG, make_entry, read_texts, supervisor, text

RUNNING = (SLUG, "Nestbox", "started")
UUID = "0b6f6c1e00004000800000000000000a"


STOPPED = (SLUG, "Nestbox", "stopped")


async def _start(hass: HomeAssistant) -> ConfigFlowResult:
    """Add the integration as a user does."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def _go_on(
    hass: HomeAssistant, result: ConfigFlowResult, user_input: dict[str, Any]
) -> ConfigFlowResult:
    """Submit the page the flow shows."""
    return await hass.config_entries.flow.async_configure(result["flow_id"], user_input)


async def _end(hass: HomeAssistant, result: ConfigFlowResult) -> ConfigFlowResult:
    """Wait for the work a flow shows; return what the open page shows then."""
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    await hass.async_block_till_done(wait_background_tasks=True)
    return await hass.config_entries.flow.async_configure(result["flow_id"])


def _assert_entry(result: ConfigFlowResult, slug: str = SLUG) -> None:
    """Check the entry a flow ends with, and the way it shows to the panel."""
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"slug": slug}
    assert result["result"].unique_id == slug
    for language in ("en", "zh-Hant"):
        assert f"](/app/{slug})" in text(result, language)


async def test_one_running_app_gives_an_entry(hass: HomeAssistant) -> None:
    """The only app is taken without a question."""
    with supervisor(RUNNING, ("core_ssh", "Terminal", "started")) as fake:
        result = await _start(hass)
    _assert_entry(result)
    assert result["title"] == "Nestbox"
    assert not fake.has_changed()


async def test_stopped_app_is_started(hass: HomeAssistant) -> None:
    """An installed app that does not run is started, then set up."""
    with supervisor(STOPPED) as fake:
        result = await _start(hass)
        assert result["progress_action"] == "start"
        assert text(result)
        _assert_entry(await _end(hass, result))
    fake.start.assert_awaited_once_with(SLUG)
    fake.add_repository.assert_not_called()
    fake.install.assert_not_called()
    fake.set_options.assert_not_called()


async def test_app_has_an_entry(hass: HomeAssistant) -> None:
    """One app has one entry; asking for another does not start the app."""
    make_entry().add_to_hass(hass)
    for app in (RUNNING, STOPPED):
        with supervisor(app) as fake:
            result = await _start(hass)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "already_configured"
        assert text(result)
        assert not fake.has_changed()


SEVERAL = (
    RUNNING,
    ("32eb3618_nestbox", "Nestbox", "stopped"),
    ("local_nestbox_dev", "Nestbox (dev)", "started"),
)


def _choice(result: ConfigFlowResult) -> dict[str, str]:
    """Return the apps a flow offers."""
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "choose"
    schema = result["data_schema"]
    assert schema is not None
    (apps,) = schema.schema.values()
    offered: dict[str, str] = apps.container
    return offered


async def test_several_apps_give_a_choice(hass: HomeAssistant) -> None:
    """The user says which app; a stopped one is started only once it is chosen."""
    with supervisor(*SEVERAL) as fake:
        result = await _start(hass)
        assert _choice(result) == {
            SLUG: f"Nestbox ({SLUG})",
            "32eb3618_nestbox": "Nestbox (32eb3618_nestbox)",
            "local_nestbox_dev": "Nestbox (dev) (local_nestbox_dev)",
        }
        assert text(result)
        assert not fake.has_changed()
        result = await _go_on(hass, result, {"slug": "local_nestbox_dev"})
        _assert_entry(result, "local_nestbox_dev")
        assert result["title"] == "Nestbox (dev)"
        assert not fake.has_changed()

        # The next one: the app that is set up is not offered again.
        result = await _start(hass)
        assert set(_choice(result)) == {SLUG, "32eb3618_nestbox"}
        result = await _go_on(hass, result, {"slug": "32eb3618_nestbox"})
        _assert_entry(await _end(hass, result), "32eb3618_nestbox")
        fake.start.assert_awaited_once_with("32eb3618_nestbox")

        # A single one that is left is not taken without a question.
        result = await _start(hass)
        assert set(_choice(result)) == {SLUG}
        _assert_entry(await _go_on(hass, result, {"slug": SLUG}))

        result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_chosen_app_is_gone(hass: HomeAssistant) -> None:
    """The choice looks at the apps again."""
    with supervisor(*SEVERAL) as fake:
        result = await _start(hass)
        del fake.apps[SLUG]
        result = await _go_on(hass, result, {"slug": SLUG})
        assert set(_choice(result)) == {"32eb3618_nestbox", "local_nestbox_dev"}


@pytest.mark.parametrize("sidebar", [True, False])
async def test_no_app(hass: HomeAssistant, sidebar: bool) -> None:
    """After one yes the app is installed, started and set up, and before it nothing."""
    with supervisor() as fake:
        result = await _start(hass)
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "confirm"
        assert "https://github.com/KitSprout/nestbox-ha" in text(result)
        assert result["data_schema"] is not None
        assert result["data_schema"]({}) == {"sidebar": True}
        await hass.async_block_till_done(wait_background_tasks=True)
        assert not fake.has_changed()

        result = await _go_on(hass, result, {} if sidebar else {"sidebar": False})
        assert result["progress_action"] == "install"
        assert text(result)
        result = await _end(hass, result)
    _assert_entry(result)
    assert result["title"] == "Nestbox"
    fake.add_repository.assert_awaited_once_with(
        StoreAddRepository(repository="https://github.com/KitSprout/nestbox-ha")
    )
    fake.install.assert_awaited_once_with(SLUG)
    fake.start.assert_awaited_once_with(SLUG)
    if sidebar:
        fake.set_options.assert_awaited_once_with(
            SLUG, AddonsOptions(ingress_panel=True)
        )
    else:
        fake.set_options.assert_not_called()


async def test_installation_fails(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The user sees the reason and another way; the setup can be started again."""
    with supervisor() as fake:
        build = fake.install.side_effect
        fake.install.side_effect = SupervisorError("The build failed")
        result = await _go_on(hass, await _start(hass), {})
        result = await _end(hass, result)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "install_failed"
        for language in ("en", "zh-Hant"):
            assert "The build failed" in text(result, language)
            assert (
                "](https://my.home-assistant.io/redirect/supervisor_addon/"
                f"?addon={SLUG}&repository_url="
                "https%3A%2F%2Fgithub.com%2FKitSprout%2Fnestbox-ha)"
            ) in text(result, language)
        assert "The build failed" in caplog.text
        fake.start.assert_not_called()
        assert not hass.config_entries.async_entries(DOMAIN)

        fake.install.side_effect = build
        result = await _go_on(hass, await _start(hass), {})
        _assert_entry(await _end(hass, result))


async def test_app_does_not_start(hass: HomeAssistant) -> None:
    """The user is led to the app; the next setup starts it and installs nothing."""
    with supervisor() as fake:
        start = fake.start.side_effect
        fake.start.side_effect = SupervisorError("A port is in use")
        result = await _go_on(hass, await _start(hass), {})
        result = await _end(hass, result)
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "start_failed"
        for language in ("en", "zh-Hant"):
            assert "A port is in use" in text(result, language)
            assert f"](/config/app/{SLUG}/info)" in text(result, language)

        fake.start.side_effect = start
        _assert_entry(await _end(hass, await _start(hass)))
    fake.install.assert_awaited_once()


async def test_supervisor_goes_silent_during_the_work(hass: HomeAssistant) -> None:
    """The state of the app is then unknown, and so is said."""
    with supervisor(STOPPED) as fake:
        fake.start.side_effect = SupervisorError("down")
        apps = fake.client.addons.list.side_effect
        fake.client.addons.list.side_effect = [await apps(), SupervisorError("down")]
        result = await _end(hass, await _start(hass))
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "supervisor_silent"


async def test_page_closed_during_the_build_and_added_again(
    hass: HomeAssistant,
) -> None:
    """The next flow goes on with the same work, without asking again."""
    with supervisor() as fake:
        fake.built.clear()
        result = await _go_on(hass, await _start(hass), {})
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        hass.config_entries.flow.async_abort(result["flow_id"])
        await hass.async_block_till_done()

        result = await _start(hass)
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        assert result["progress_action"] == "install"
        # The page can be loaded again meanwhile.
        shown = await hass.config_entries.flow.async_configure(result["flow_id"])
        assert shown["type"] is FlowResultType.SHOW_PROGRESS

        fake.built.set()
        _assert_entry(await _end(hass, result))
    fake.add_repository.assert_awaited_once()
    fake.install.assert_awaited_once()
    fake.start.assert_awaited_once()
    assert list(fake.apps) == [SLUG]


async def test_page_closed_before_the_start_and_added_again(
    hass: HomeAssistant,
) -> None:
    """An app that is installed and about to be started is started once."""
    with supervisor() as fake:
        starting = asyncio.Event()

        async def start(slug: str) -> None:
            await starting.wait()
            fake.apps[slug][1] = "started"

        fake.start.side_effect = start
        result = await _go_on(hass, await _start(hass), {})
        hass.config_entries.flow.async_abort(result["flow_id"])
        assert fake.apps[SLUG] == ["Nestbox", "stopped"]
        result = await _start(hass)
        starting.set()
        _assert_entry(await _end(hass, result))
    fake.install.assert_awaited_once()
    fake.start.assert_awaited_once()


async def test_page_closed_for_good(hass: HomeAssistant) -> None:
    """The work goes on without a page; the entry waits for the user."""
    with supervisor() as fake:
        fake.built.clear()
        result = await _go_on(hass, await _start(hass), {})
        hass.config_entries.flow.async_abort(result["flow_id"])
        fake.built.set()
        await hass.async_block_till_done(wait_background_tasks=True)
        assert fake.apps == {SLUG: ["Nestbox", "started"]}
        fake.set_options.assert_awaited_once()
        assert not hass.config_entries.async_entries(DOMAIN)

        assert (await _offer(hass))["step_id"] == "confirm_discovery"
        _assert_entry(await _start(hass))


async def test_failure_without_a_page(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """A failure nobody sees is in the log."""
    with supervisor() as fake:
        fake.built.clear()
        result = await _go_on(hass, await _start(hass), {})
        hass.config_entries.flow.async_abort(result["flow_id"])
        fake.install.side_effect = None
        fake.start.side_effect = SupervisorError("A port is in use")
        fake.built.set()
        await hass.async_block_till_done(wait_background_tasks=True)
        gc.collect()
    assert "A port is in use" in caplog.text
    assert "never retrieved" not in caplog.text


async def test_home_assistant_restarted_during_the_build(hass: HomeAssistant) -> None:
    """The Supervisor builds on; the request made after the restart waits for that."""
    with supervisor() as fake:
        fake.in_store = True
        fake.built.clear()
        before = hass.async_create_task(fake.install(SLUG))
        result = await _start(hass)
        assert result["step_id"] == "confirm"
        result = await _go_on(hass, result, {})
        assert result["type"] is FlowResultType.SHOW_PROGRESS
        fake.built.set()
        await before
        _assert_entry(await _end(hass, result))
    assert list(fake.apps) == [SLUG]
    fake.set_options.assert_awaited_once()
    fake.start.assert_awaited_once()


async def test_home_assistant_stops_during_the_build(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The stop does not wait for the build."""
    with supervisor() as fake:
        fake.built.clear()
        await _go_on(hass, await _start(hass), {})
        await hass.async_stop(force=True)
    assert "was not set up" not in caplog.text
    assert "never retrieved" not in caplog.text


async def test_installed_by_hand_beside_the_page(hass: HomeAssistant) -> None:
    """What is there at the submit is not installed again."""
    with supervisor() as fake:
        result = await _start(hass)
        fake.apps[SLUG] = ["Nestbox", "started"]
        _assert_entry(await _end(hass, await _go_on(hass, result, {})))
    fake.add_repository.assert_not_called()
    fake.install.assert_not_called()


async def test_two_pages(hass: HomeAssistant) -> None:
    """Two flows wait for the same work and make one entry."""
    with supervisor() as fake:
        fake.built.clear()
        first = await _start(hass)
        second = await _start(hass)
        first = await _go_on(hass, first, {})
        second = await _go_on(hass, second, {})
        fake.built.set()
        _assert_entry(await _end(hass, first))
    fake.install.assert_awaited_once()
    assert not hass.config_entries.flow.async_progress()
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_app_of_an_entry_was_uninstalled(hass: HomeAssistant) -> None:
    """The app comes back and the entry it has stays the only one."""
    entry = make_entry()
    entry.add_to_hass(hass)
    with supervisor() as fake:
        result = await _go_on(hass, await _start(hass), {})
        result = await _end(hass, result)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "app_installed_again"
    assert f"/app/{SLUG}" in text(result)
    assert fake.apps == {SLUG: ["Nestbox", "started"]}
    assert hass.config_entries.async_entries(DOMAIN) == [entry]


async def test_without_a_supervisor(hass: HomeAssistant) -> None:
    """Home Assistant without apps is told where Nestbox runs."""
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_supported"
    assert "https://github.com/KitSprout/nestbox" in text(result)


async def test_supervisor_without_an_answer(hass: HomeAssistant) -> None:
    """The setup can be started again when the Supervisor did not answer."""
    with supervisor(error=SupervisorError("down")):
        result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "supervisor_silent"
    assert text(result)


async def _offer(
    hass: HomeAssistant, slug: str = SLUG, config: dict[str, Any] | None = None
) -> ConfigFlowResult:
    """Offer the setup as the app does, by a message of the Supervisor."""
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_HASSIO},
        data=HassioServiceInfo(
            config={"slug": slug} if config is None else config,
            name="Nestbox",
            slug=slug,
            uuid=UUID,
        ),
    )


async def test_offer_waits_for_the_user(hass: HomeAssistant) -> None:
    """The offered setup names the app; only its confirmation makes the entry."""
    with supervisor(("local_nestbox_dev", "Nestbox (dev)", "started"), RUNNING):
        result = await _offer(hass)
        await hass.async_block_till_done()
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "confirm_discovery"
        assert not result["data_schema"]
        assert result["description_placeholders"] == {"app": "Nestbox"}
        assert not hass.config_entries.async_entries(DOMAIN)
        (card,) = hass.config_entries.flow.async_progress()
        assert card["context"]["title_placeholders"] == {"name": "Nestbox"}

        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Nestbox"
    assert result["data"] == {"slug": SLUG}
    # The message's own id would let the entry go with the message.
    assert result["result"].unique_id == SLUG


@pytest.mark.parametrize(
    ("app", "slug", "config", "reason"),
    [
        (RUNNING, SLUG, {}, "invalid_discovery"),
        (RUNNING, SLUG, {"slug": 7}, "invalid_discovery"),
        (RUNNING, "core_ssh", {"slug": SLUG}, "invalid_discovery"),
        (RUNNING, "core_ssh", None, "invalid_discovery"),
        (RUNNING, "32eb3618_nestbox", None, "invalid_discovery"),
        ((SLUG, "Nestbox", "stopped"), SLUG, None, "app_not_running"),
    ],
)
async def test_offer_that_cannot_be_taken(
    hass: HomeAssistant,
    app: tuple[str, str, str],
    slug: str,
    config: dict[str, Any] | None,
    reason: str,
) -> None:
    """Only a running Nestbox app can offer the setup, and only its own."""
    with supervisor(app):
        result = await _offer(hass, slug, config)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert text(result)


async def test_offer_without_a_supervisor(hass: HomeAssistant) -> None:
    """An offer is judged by the Supervisor's own list of apps."""
    assert (await _offer(hass))["reason"] == "not_supported"
    with supervisor(error=SupervisorError("down")):
        assert (await _offer(hass))["reason"] == "supervisor_silent"


async def test_app_stops_before_the_confirmation(hass: HomeAssistant) -> None:
    """The confirmation looks at the app again."""
    with supervisor(RUNNING):
        result = await _offer(hass)
    with supervisor((SLUG, "Nestbox", "stopped")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "app_not_running"
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize("kwargs", [{}, {"source": SOURCE_IGNORE}])
async def test_offer_with_an_entry(hass: HomeAssistant, kwargs: dict[str, Any]) -> None:
    """An app that is set up, or whose offer the user ignores, makes no card."""
    make_entry(**kwargs).add_to_hass(hass)
    with supervisor(RUNNING):
        result = await _offer(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert not hass.config_entries.flow.async_progress()


async def test_one_card(hass: HomeAssistant) -> None:
    """The same offer sent again adds no second card."""
    with supervisor(RUNNING):
        await _offer(hass)
        result = await _offer(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_in_progress"
    assert len(hass.config_entries.flow.async_progress()) == 1


async def test_added_by_hand_beside_the_card(hass: HomeAssistant) -> None:
    """The user does not have to find the card; it goes once there is an entry."""
    with supervisor(RUNNING):
        await _offer(hass)
        result = await _start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert not hass.config_entries.flow.async_progress()
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


async def test_offer_during_the_setup(hass: HomeAssistant) -> None:
    """The app starts before the entry is there; its offer adds no card then."""
    with supervisor() as fake:
        result = await _go_on(hass, await _start(hass), {})
        await hass.async_block_till_done(wait_background_tasks=True)
        assert fake.apps == {SLUG: ["Nestbox", "started"]}
        assert (await _offer(hass))["reason"] == "already_in_progress"
        _assert_entry(await _end(hass, result))


async def test_stopped_app_started_beside_its_card(hass: HomeAssistant) -> None:
    """The card of an app that stopped does not end the user's own setup."""
    with supervisor(RUNNING) as fake:
        await _offer(hass)
        fake.apps[SLUG][1] = "stopped"
        _assert_entry(await _end(hass, await _start(hass)))
    assert not hass.config_entries.flow.async_progress()


async def test_confirmed_after_the_entry_was_made(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """A confirmation that comes late makes no second entry."""
    with supervisor(RUNNING):
        result = await _offer(hass)
        config_entry.add_to_hass(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN) == [config_entry]


async def test_ignored_offer_and_added_by_hand(hass: HomeAssistant) -> None:
    """Who ignored the card can still add the integration."""
    with supervisor(RUNNING):
        await _offer(hass)
        await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IGNORE},
            data={"unique_id": SLUG, "title": "Nestbox"},
        )
        assert not hass.config_entries.flow.async_progress()
        (ignored,) = hass.config_entries.async_entries(DOMAIN)
        assert ignored.source == SOURCE_IGNORE
        result = await _start(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    assert entry.source == SOURCE_USER


async def test_removed_entry_stays_away(hass: HomeAssistant) -> None:
    """Home Assistant reads the Supervisor's message again; that gives a card only."""
    assert await async_setup_component(hass, "http", {})
    client = SimpleNamespace(
        addons=SimpleNamespace(
            addon_info=AsyncMock(return_value=SimpleNamespace(name="Nestbox"))
        ),
        discovery=SimpleNamespace(
            get=AsyncMock(
                side_effect=lambda uuid: SimpleNamespace(
                    addon=SLUG, service=DOMAIN, uuid=uuid, config={"slug": SLUG}
                )
            )
        ),
    )
    with (
        patch(
            "homeassistant.components.hassio.discovery.get_supervisor_client",
            return_value=client,
        ),
        supervisor(RUNNING),
    ):
        async_setup_discovery_view(hass)
        await HassIODiscovery(hass).async_rediscover(UUID)
        await hass.async_block_till_done()
        (card,) = hass.config_entries.flow.async_progress()
        result = await hass.config_entries.flow.async_configure(card["flow_id"], {})
        entry = result["result"]
        await hass.async_block_till_done()

        await hass.config_entries.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        assert not hass.config_entries.async_entries(DOMAIN)
        (card,) = hass.config_entries.flow.async_progress()
        assert card["step_id"] == "confirm_discovery"


async def test_options(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    """The titles of sessions are shown until the user turns that off."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    options = hass.config_entries.options
    for shows in (True, False):
        assert config_entry.runtime_data.shows_titles is shows
        form = await options.async_init(config_entry.entry_id)
        assert form["type"] is FlowResultType.FORM
        schema = form["data_schema"]
        assert schema is not None
        assert schema({}) == {"session_titles": shows}
        done = await options.async_configure(form["flow_id"], {"session_titles": False})
        assert done["type"] is FlowResultType.CREATE_ENTRY
        # The entry is loaded again with them.
        await hass.async_block_till_done()
    assert config_entry.options == {"session_titles": False}
    for language in ("en", "zh-Hant"):
        texts = read_texts(language)["options"]["step"]["init"]
        assert (
            set(texts["data"]) == set(texts["data_description"]) == {"session_titles"}
        )

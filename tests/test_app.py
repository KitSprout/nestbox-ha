"""Tests of the search for the Nestbox app."""

import hashlib

from aiohasupervisor import (
    SupervisorBadRequestError,
    SupervisorError,
    SupervisorNotFoundError,
    SupervisorTimeoutError,
)
from homeassistant.core import HomeAssistant
import pytest

from custom_components.nestbox import app as nestbox_app
from custom_components.nestbox.app import (
    REPOSITORY,
    STORE_SLUG,
    FoundApp,
    InstallFailedError,
    StartFailedError,
    SupervisorSilentError,
    async_install_and_start,
    async_start,
    find_apps,
)

from .common import supervisor

READY = FoundApp(STORE_SLUG, "Nestbox", "started")


def test_store_slug_comes_from_the_repository() -> None:
    """The Supervisor makes the slug's first part from the repository's address."""
    digest = hashlib.sha1(REPOSITORY.lower().encode()).hexdigest()
    assert f"{digest[:8]}_nestbox" == STORE_SLUG


async def test_finds_every_nestbox_app(hass: HomeAssistant) -> None:
    """Any repository's Nestbox counts, and the local development copy."""
    with supervisor(
        ("44225ccf_nestbox", "Nestbox", "started"),
        ("32eb3618_nestbox", "Nestbox", "stopped"),
        ("local_nestbox_dev", "Nestbox (dev)", "error"),
        ("core_ssh", "Terminal", "started"),
        ("a0d7b954_nestbox_tools", "Tools", "started"),
    ):
        assert await find_apps(hass) == [
            FoundApp("44225ccf_nestbox", "Nestbox", "started"),
            FoundApp("32eb3618_nestbox", "Nestbox", "stopped"),
            FoundApp("local_nestbox_dev", "Nestbox (dev)", "error"),
        ]


async def test_supervisor_without_an_answer(hass: HomeAssistant) -> None:
    """An error of the Supervisor's client does not leave the module."""
    with (
        supervisor(error=SupervisorError("down")),
        pytest.raises(SupervisorSilentError),
    ):
        await find_apps(hass)


async def test_repository_was_added_before(hass: HomeAssistant) -> None:
    """A repository in the store, without its app installed, is no failure."""
    with supervisor() as fake:
        fake.in_store = True
        assert await async_install_and_start(hass, sidebar=False) == READY
    fake.add_repository.assert_awaited_once()


async def test_repository_takes_longer_than_the_request(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Supervisor goes on after the request's end, so the store is looked at."""
    monkeypatch.setattr(nestbox_app, "STORE_POLL", 0)
    with supervisor() as fake:
        fake.add_repository.side_effect = SupervisorTimeoutError("Timeout")
        missing = SupervisorNotFoundError("not there yet")
        fake.app_in_store.side_effect = [missing, missing, None]
        assert await async_install_and_start(hass, sidebar=False) == READY
    fake.add_repository.assert_awaited_once()
    assert fake.app_in_store.await_count == 3


@pytest.mark.parametrize(
    ("error", "looks", "reason"),
    [
        (SupervisorTimeoutError("Timeout"), 3, "The repository did not come"),
        (None, 3, "not there"),
        (SupervisorBadRequestError("No internet"), 1, "No internet"),
    ],
)
async def test_app_does_not_come_into_the_store(
    hass: HomeAssistant,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception | None,
    looks: int,
    reason: str,
) -> None:
    """The look into the store ends, at once where the Supervisor refused."""
    monkeypatch.setattr(nestbox_app, "STORE_POLL", 0.02)
    monkeypatch.setattr(nestbox_app, "STORE_LIMIT", 0.03)
    with supervisor() as fake:
        fake.add_repository.side_effect = error
        fake.app_in_store.side_effect = SupervisorNotFoundError("not there")
        with pytest.raises(InstallFailedError, match=reason):
            await async_install_and_start(hass, sidebar=True)
    assert fake.app_in_store.await_count == looks
    fake.install.assert_not_called()


async def test_repository_refused_but_app_in_store(hass: HomeAssistant) -> None:
    """What counts is the store, whatever the Supervisor says of the request."""
    with supervisor() as fake:
        fake.in_store = True
        fake.add_repository.side_effect = SupervisorBadRequestError("already there")
        assert await async_install_and_start(hass, sidebar=False) == READY


async def test_sidebar_is_not_worth_a_failure(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """The user can switch it on the app's page; the setup goes on."""
    with supervisor() as fake:
        fake.set_options.side_effect = SupervisorError("no")
        assert await async_install_and_start(hass, sidebar=True) == READY
    assert "sidebar" in caplog.text


async def test_app_ends_at_once(hass: HomeAssistant) -> None:
    """A start without an error counts only if the app runs."""
    with supervisor((STORE_SLUG, "Nestbox", "error")) as fake:
        fake.start.side_effect = None
        with pytest.raises(StartFailedError, match="error"):
            await async_start(hass, STORE_SLUG)


async def test_start_takes_longer_than_the_request(hass: HomeAssistant) -> None:
    """An app that runs has started, whatever became of the request."""
    with supervisor((STORE_SLUG, "Nestbox", "stopped")) as fake:
        start = fake.start.side_effect

        async def slow(slug: str) -> None:
            await start(slug)
            raise SupervisorTimeoutError("Timeout")

        fake.start.side_effect = slow
        assert await async_start(hass, STORE_SLUG) == READY

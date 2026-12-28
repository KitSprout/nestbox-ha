"""Tests of the search for the Nestbox app."""

import hashlib

from aiohasupervisor import SupervisorError, SupervisorTimeoutError
from homeassistant.core import HomeAssistant
import pytest

from custom_components.nestbox.app import (
    REPOSITORY,
    STORE_SLUG,
    FoundApp,
    StartFailedError,
    SupervisorSilentError,
    account_of,
    async_start,
    find_apps,
    is_nestbox,
)

from .common import APP_VERSION, supervisor

READY = FoundApp(STORE_SLUG, "Nestbox", "started", APP_VERSION)


def test_store_slug_comes_from_the_repository() -> None:
    """The Supervisor makes the slug's first part from the repository's address."""
    digest = hashlib.sha1(REPOSITORY.lower().encode()).hexdigest()
    assert f"{digest[:8]}_nestbox" == STORE_SLUG


async def test_finds_every_nestbox_app(hass: HomeAssistant) -> None:
    """Any repository's Nestbox counts, and the local development copy."""
    with supervisor(
        ("44225ccf_nestbox", "Nestbox", "started"),
        ("32eb3618_nestbox", "Nestbox", "stopped"),
        ("local_nestbox", "Nestbox (dev)", "error"),
        ("core_ssh", "Terminal", "started"),
        ("a0d7b954_nestbox_tools", "Tools", "started"),
    ) as fake:
        fake.versions["32eb3618_nestbox"] = None
        assert await find_apps(hass) == [
            FoundApp("44225ccf_nestbox", "Nestbox", "started", APP_VERSION),
            FoundApp("32eb3618_nestbox", "Nestbox", "stopped", ""),
            FoundApp("local_nestbox", "Nestbox (dev)", "error", APP_VERSION),
        ]


async def test_supervisor_without_an_answer(hass: HomeAssistant) -> None:
    """An error of the Supervisor's client does not leave the module."""
    with (
        supervisor(error=SupervisorError("down")),
        pytest.raises(SupervisorSilentError),
    ):
        await find_apps(hass)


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


@pytest.mark.parametrize(
    ("slug", "account"),
    [
        ("44225ccf_nestbox", ""),
        ("local_nestbox", ""),
        ("local_nestbox-user", "user"),
        ("local_nestbox-a1", "a1"),
        ("local_nestbox_dev", ""),
        ("local_nestbox-dev", ""),
        ("local_nestbox_user", ""),
        ("local_nestbox-terminal", ""),
        ("local_nestbox-a_b", ""),
        ("local_nestbox-" + "x" * 17, ""),
        ("other_app", ""),
    ],
)
def test_account_of(slug: str, account: str) -> None:
    """Only a local app of the form of a further account has one; a trial copy has none."""
    assert account_of(slug) == account
    assert is_nestbox(slug) == (slug.endswith("_nestbox") or account != "")

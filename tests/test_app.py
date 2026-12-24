"""Tests of the search for the Nestbox app."""

import hashlib

from aiohasupervisor import SupervisorError
from homeassistant.core import HomeAssistant
import pytest

from custom_components.nestbox.app import (
    REPOSITORY,
    STORE_SLUG,
    FoundApp,
    SupervisorSilentError,
    find_apps,
)

from .common import supervisor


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

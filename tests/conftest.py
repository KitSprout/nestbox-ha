"""Fixtures of the Nestbox integration's tests."""

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.nestbox.const import CONF_SLUG, DOMAIN

from .common import SLUG


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return the entry of the published app."""
    return MockConfigEntry(
        domain=DOMAIN, title="Nestbox", data={CONF_SLUG: SLUG}, unique_id=SLUG
    )

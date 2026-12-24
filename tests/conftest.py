"""Fixtures of the Nestbox integration's tests."""

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.syrupy import HomeAssistantSnapshotExtension
from syrupy.assertion import SnapshotAssertion

from .common import make_entry


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return the entry of the published app."""
    return make_entry()


@pytest.fixture
def snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Write Home Assistant's objects in a readable form."""
    return snapshot.use_extension(HomeAssistantSnapshotExtension)

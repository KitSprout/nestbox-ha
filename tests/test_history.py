"""Test of the history across the take-over."""

from datetime import timedelta
from typing import Any

from homeassistant.components.recorder import Recorder, history
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.recorder.common import async_wait_recording_done
from pytest_homeassistant.typing import ClientSessionGenerator

from .common import load_payload, post, start

USAGE = "sensor.nestbox_usage_session"


@pytest.fixture
def mock_recorder_before_hass(async_test_recorder: Any) -> None:
    """Prepare the recorder, which has to be there before Home Assistant."""


async def test_history_goes_on(
    hass: HomeAssistant,
    recorder_mock: Recorder,
    hass_client: ClientSessionGenerator,
    config_entry: MockConfigEntry,
) -> None:
    """The app's values and the sensor's are one history."""
    before = dt_util.utcnow() - timedelta(seconds=1)
    client = await start(hass, hass_client, config_entry)
    hass.states.async_set(USAGE, "10", {"unit_of_measurement": "%"})
    await async_wait_recording_done(hass)
    assert await post(client, load_payload()) == 200
    await async_wait_recording_done(hass)
    rows = await recorder_mock.async_add_executor_job(
        lambda: history.state_changes_during_period(hass, before, None, USAGE)
    )
    values = [getattr(state, "state", None) for state in rows[USAGE]]
    assert [value for value in values if value] == ["10", "12.5"]

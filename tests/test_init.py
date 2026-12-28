"""Tests of loading, unloading and the files that describe the integration."""

import json
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant.common import MockConfigEntry
import yaml

FOLDER = Path(__file__).parent.parent / "custom_components" / "nestbox"


async def test_load_unload(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    """An entry loads, unloads and loads again."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.LOADED


def _shape(texts: Any) -> Any:
    """Return the keys of a translation file with each text's placeholders."""
    if isinstance(texts, dict):
        return {key: _shape(value) for key, value in texts.items()}
    return sorted(part.partition("}")[0] for part in texts.split("{")[1:])


def test_translations_have_the_same_texts() -> None:
    """Both languages have every text, with the same placeholders."""
    english, chinese = (
        json.loads((FOLDER / "translations" / f"{name}.json").read_text("utf-8"))
        for name in ("en", "zh-Hant")
    )
    assert _shape(english) == _shape(chinese)


@pytest.mark.parametrize("name", ["config.yaml", "config.yml", "config.json"])
def test_no_file_looks_like_an_app(name: str) -> None:
    """The Supervisor takes any file of these names for an app."""
    root = FOLDER.parent.parent
    for folder in ("custom_components", "tests"):
        assert not [
            path
            for path in (root / folder).rglob(name)
            if "testing_config" not in path.parts
        ]


def test_quality_scale_has_known_states() -> None:
    """Each rule is done, exempt with its reason, or still to do."""
    rules = yaml.safe_load((FOLDER / "quality_scale.yaml").read_text("utf-8"))["rules"]
    for name, rule in rules.items():
        if isinstance(rule, dict):
            assert rule["status"] in ("exempt", "todo"), name
            assert rule["comment"], name
        else:
            assert rule in ("done", "todo"), name

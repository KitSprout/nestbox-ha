"""Helpers of the Nestbox integration's tests."""

from collections.abc import Iterator
from contextlib import contextmanager
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohasupervisor.models import AddonState
from aiohttp.test_utils import TestClient
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.const import CONF_SLUG, DOMAIN

SLUG = "44225ccf_nestbox"
URL = "/api/nestbox/state"
FIXTURES = Path(__file__).parent / "fixtures"
TRANSLATIONS = (
    Path(__file__).parent.parent
    / "custom_components"
    / "nestbox"
    / "translations"
    / "en.json"
)


@contextmanager
def supervisor(
    *apps: tuple[str, str, str], error: Exception | None = None
) -> Iterator[None]:
    """Stand in for the Supervisor with these installed apps: slug, name, state."""
    client = SimpleNamespace(
        addons=SimpleNamespace(
            list=AsyncMock(
                side_effect=error,
                return_value=[
                    SimpleNamespace(slug=slug, name=name, state=AddonState(state))
                    for slug, name, state in apps
                ],
            )
        )
    )
    with (
        patch("custom_components.nestbox.app.is_hassio", return_value=True),
        patch(
            "homeassistant.components.hassio.get_supervisor_client", return_value=client
        ),
    ):
        yield


def text(result: ConfigFlowResult) -> str:
    """Return the English text a flow ends with, its placeholders filled in."""
    texts = json.loads(TRANSLATIONS.read_text("utf-8"))["config"]["abort"]
    message: str = texts[result["reason"]]
    return message.format(**(result["description_placeholders"] or {}))


def load_payload(name: str = "payload") -> dict[str, Any]:
    """Return data as the app sends them."""
    payload: dict[str, Any] = json.loads((FIXTURES / f"{name}.json").read_text("utf-8"))
    return payload


def make_entry(
    slug: str = SLUG, title: str = "Nestbox", **kwargs: Any
) -> MockConfigEntry:
    """Return an entry of an app."""
    return MockConfigEntry(
        domain=DOMAIN, title=title, data={CONF_SLUG: slug}, unique_id=slug, **kwargs
    )


async def start(
    hass: HomeAssistant, new_client: ClientSessionGenerator, *entries: MockConfigEntry
) -> TestClient:
    """Load the entries and return a client that speaks as the Supervisor does."""
    for entry in entries:
        entry.add_to_hass(hass)
    assert await async_setup_component(hass, DOMAIN, {})
    assert await async_setup_component(hass, "api", {})
    await hass.async_block_till_done()
    return await new_client()


async def post(client: TestClient, payload: Any) -> int:
    """Send data as the app does; return the status of the answer."""
    response = await client.post(URL, json=payload)
    return response.status


async def app_writes(client: TestClient, payload: dict[str, Any]) -> None:
    """Write the entities as the app does where no integration takes its data."""
    for ref in payload["entities"]:
        response = await client.post(
            f"/api/states/{ref['entity_id']}",
            json={"state": "from_app", "attributes": {"icon": "mdi:feather"}},
        )
        assert response.status in (200, 201)


def folders(*names: tuple[str, str]) -> dict[str, Any]:
    """Return data with these folders: name, end of the entity id the app lists."""
    payload = load_payload()
    online = payload["status"]["folders"][0]
    payload["status"]["folders"] = [online | {"short": name} for name, _ in names]
    payload["entities"] = [
        {"entity_id": f"sensor.nestbox_folder_{end}", "folder": name}
        for name, end in names
    ]
    return payload


def shown(hass: HomeAssistant) -> dict[str, str]:
    """Return the state of every sensor."""
    return {state.entity_id: state.state for state in hass.states.async_all("sensor")}

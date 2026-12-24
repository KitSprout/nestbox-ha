"""Helpers of the Nestbox integration's tests."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

from aiohasupervisor import (
    StoreRepositoryAlreadyAddedError,
    SupervisorBadRequestError,
    SupervisorNotFoundError,
)
from aiohasupervisor.models import (
    AddonState,
    ContextType,
    IssueType,
    StoreAddRepository,
)
from aiohttp.test_utils import TestClient
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.repairs import RepairsFlowResult
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.nestbox.const import CONF_SLUG, DOMAIN

SLUG = "44225ccf_nestbox"
URL = "/api/nestbox/state"
FIXTURES = Path(__file__).parent / "fixtures"
TRANSLATIONS = (
    Path(__file__).parent.parent / "custom_components" / "nestbox" / "translations"
)


class FakeSupervisor:
    """The Supervisor as the integration uses it: a store, and the installed apps."""

    def __init__(
        self, apps: tuple[tuple[str, str, str], ...], error: Exception | None
    ) -> None:
        """Start with these installed apps: slug, name, state."""
        self.apps = {slug: [name, state] for slug, name, state in apps}
        self.in_store = False
        # The slugs of the apps the Supervisor itself reports, and with what.
        self.issues: list[tuple[str, IssueType]] = []
        # Cleared, a build does not end until it is set.
        self.built = asyncio.Event()
        self.built.set()
        self.add_repository = AsyncMock(side_effect=self._add_repository)
        self.app_in_store = AsyncMock(side_effect=self._app_in_store)
        self.install = AsyncMock(side_effect=self._install)
        self.set_options = AsyncMock()
        self.start = AsyncMock(side_effect=self._start)
        self.client = SimpleNamespace(
            addons=SimpleNamespace(
                list=AsyncMock(side_effect=error or self._list),
                set_addon_options=self.set_options,
                start_addon=self.start,
            ),
            resolution=SimpleNamespace(info=AsyncMock(side_effect=self._resolution)),
            store=SimpleNamespace(
                add_repository=self.add_repository,
                addon_info=self.app_in_store,
                install_addon=self.install,
            ),
        )

    def has_changed(self) -> bool:
        """Return whether anything but a question came."""
        return any(
            call.called
            for call in (
                self.add_repository,
                self.install,
                self.set_options,
                self.start,
            )
        )

    async def _list(self) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(slug=slug, name=name, state=AddonState(state))
            for slug, (name, state) in self.apps.items()
        ]

    async def _resolution(self) -> SimpleNamespace:
        return SimpleNamespace(
            issues=[
                SimpleNamespace(type=kind, context=ContextType.ADDON, reference=slug)
                for slug, kind in self.issues
            ]
        )

    async def _add_repository(self, options: StoreAddRepository) -> None:
        if self.in_store:
            raise StoreRepositoryAlreadyAddedError("already in the store")
        self.in_store = True

    async def _app_in_store(self, slug: str) -> None:
        if not self.in_store:
            raise SupervisorNotFoundError(f"App {slug} does not exist in the store")

    async def _install(self, slug: str) -> None:
        # Not in the list of installed apps before its end.
        await self.built.wait()
        if slug in self.apps:
            raise SupervisorBadRequestError(f"App {slug} is already installed")
        self.apps[slug] = ["Nestbox", "stopped"]

    async def _start(self, slug: str) -> None:
        self.apps[slug][1] = "started"


@contextmanager
def supervisor(
    *apps: tuple[str, str, str], error: Exception | None = None
) -> Iterator[FakeSupervisor]:
    """Stand in for the Supervisor with these installed apps: slug, name, state."""
    fake = FakeSupervisor(apps, error)
    with (
        patch("custom_components.nestbox.app.is_hassio", return_value=True),
        patch(
            "homeassistant.components.hassio.get_supervisor_client",
            return_value=fake.client,
        ),
    ):
        yield fake


def read_texts(language: str = "en") -> dict[str, Any]:
    """Return the integration's texts."""
    texts: dict[str, Any] = json.loads(
        (TRANSLATIONS / f"{language}.json").read_text("utf-8")
    )
    return texts


def text(
    result: ConfigFlowResult | RepairsFlowResult,
    language: str = "en",
    repair: str | None = None,
) -> str:
    """Return the text a flow shows, of a repair if one is named, filled in."""
    texts = read_texts(language)
    texts = texts["issues"][repair]["fix_flow"] if repair else texts["config"]
    match result["type"]:
        case FlowResultType.ABORT:
            message = texts["abort"][result["reason"]]
        case FlowResultType.CREATE_ENTRY:
            message = texts["create_entry"][result.get("description") or "default"]
        case FlowResultType.SHOW_PROGRESS:
            message = texts["progress"][result["progress_action"]]
        case _:
            message = texts["step"][result["step_id"]]["description"]
    shown: str = message.format(**(result["description_placeholders"] or {}))
    return shown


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


async def pass_time(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float
) -> None:
    """Let this much time go by."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def shown(hass: HomeAssistant) -> dict[str, str]:
    """Return the state of every sensor."""
    return {state.entity_id: state.state for state in hass.states.async_all("sensor")}


class ListeningApp:
    """An app that hears the requests of one kind, and answers each as it is told."""

    def __init__(
        self, hass: HomeAssistant, request: str, done: str, *answers: dict[str, Any]
    ) -> None:
        """Hear the requests; each of the answers, in turn, follows every one."""
        self.hass = hass
        self.requests: list[Event[dict[str, Any]]] = []
        self._done = done
        self.answers = answers
        hass.bus.async_listen(request, self._hear)

    @callback
    def _hear(self, event: Event[dict[str, Any]]) -> None:
        self.requests.append(event)
        for fields in self.answers:
            self.answer(**fields)

    def answer(self, **fields: Any) -> None:
        """Answer the last request with these fields; the app's id and slug in all."""
        self.hass.bus.async_fire(
            self._done, {"id": self.requests[-1].data["id"], "app": SLUG} | fields
        )

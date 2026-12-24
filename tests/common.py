"""Helpers of the Nestbox integration's tests."""

from collections.abc import Iterator
from contextlib import contextmanager
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohasupervisor.models import AddonState
from homeassistant.config_entries import ConfigFlowResult

SLUG = "44225ccf_nestbox"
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

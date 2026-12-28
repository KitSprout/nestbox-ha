"""The buttons: what the app does for Home Assistant, if Nestbox allows it."""

from collections.abc import Callable, Iterator
from functools import partial
from typing import override

from homeassistant.components.button import (
    ButtonDeviceClass,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import EVENT_ACTION, EVENT_ACTION_DONE
from .entity import NestboxEntity, folder_end, unique_id
from .hub import NestboxConfigEntry, NestboxHub
from .models import Payload

# The app takes several requests at once.
PARALLEL_UPDATES = 0

# Seconds the app has for its answer; it gives a command of Nestbox 50.
ANSWER_LIMIT = 60

# The actions as the app names them, and the button of each.
RESTART_FOLDER = "restart_folder"
RESTART = ButtonEntityDescription(
    key="restart",
    device_class=ButtonDeviceClass.RESTART,
    entity_category=EntityCategory.CONFIG,
)
OF_THE_HOST = {
    "check_update": ButtonEntityDescription(
        key="check_update",
        device_class=ButtonDeviceClass.UPDATE,
        entity_category=EntityCategory.CONFIG,
    ),
    "backup_now": ButtonEntityDescription(
        key="backup_now", entity_category=EntityCategory.CONFIG
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NestboxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Let the app's data say which buttons there are."""
    hub = entry.runtime_data
    hub.async_add_platform(
        lambda payload: dict(_wanted(hub, payload)), async_add_entities
    )


def _wanted(
    hub: NestboxHub, payload: Payload
) -> Iterator[tuple[str, Callable[[], NestboxEntity]]]:
    """Name the buttons of the actions the app offers."""
    if RESTART_FOLDER in payload.actions:
        for ref in payload.entities:
            if ref.folder is not None:
                yield (
                    unique_id(hub.slug, RESTART.key, ref.folder),
                    partial(
                        NestboxButton,
                        hub,
                        RESTART_FOLDER,
                        RESTART,
                        f"{RESTART.key}_{folder_end(ref, hub.id_start)}",
                        ref.folder,
                    ),
                )
    for action, description in OF_THE_HOST.items():
        if action in payload.actions:
            yield (
                unique_id(hub.slug, description.key),
                partial(NestboxButton, hub, action, description, description.key),
            )


class NestboxButton(NestboxEntity, ButtonEntity):
    """A button that has the app do one thing."""

    def __init__(
        self,
        hub: NestboxHub,
        action: str,
        description: ButtonEntityDescription,
        object_id: str,
        folder: str | None = None,
    ) -> None:
        """Make the button of the action, for a folder if one is named."""
        super().__init__(
            hub, description.key, folder, asked_id=f"button.{hub.id_start}{object_id}"
        )
        self.entity_description = description
        self._action = action
        self._attr_translation_key = description.key
        if folder is not None:
            self._attr_translation_placeholders = {"folder": folder}

    @property
    @override
    def available(self) -> bool:
        """Return whether the app offers the action now."""
        data = self.hub.data
        return super().available and data is not None and self._action in data.actions

    @override
    async def async_press(self) -> None:
        """Have the app do it, and raise what keeps it from that."""
        request = {"action": self._action}
        if self.folder is not None:
            request["folder"] = self.folder
        answer = await self.hub.async_request(
            EVENT_ACTION, EVENT_ACTION_DONE, request, ANSWER_LIMIT, self._context
        )
        if answer is None:
            raise self.hub.error("no_answer", seconds=str(ANSWER_LIMIT))
        if answer.get("status") != "ok":
            raise self.hub.error("action_failed", message=str(answer.get("message")))

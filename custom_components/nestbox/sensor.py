"""The sensors: what the app wrote before there was an integration, and more."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
import json
from typing import Any, override

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .entity import NestboxEntity, limit_name, unique_id
from .hub import NestboxConfigEntry, NestboxHub
from .models import EntityRef, Folder, Payload, Quota, Session, Status

PARALLEL_UPDATES = 0

ID_START = "sensor.nestbox_"

# The most bytes the open events' texts take as JSON: Home Assistant's history keeps
# attributes up to 16 KB.
BRIEFS_SIZE = 12000

type Value = str | float | datetime | None

FOLDER_STATES = ["online", "starting", "down", "disabled", "missing", "needs_action"]
HOST_STATES = [
    "online",
    "starting",
    "down",
    "missing",
    "needs_action",
    "not_running",
    "not_set_up",
]
WORKING = ("turn", "background")


@dataclass(frozen=True, kw_only=True)
class NestboxSensorDescription[SourceT](SensorEntityDescription):
    """A sensor, and how its value comes from its part of the app's data."""

    value: Callable[[SourceT], Value]
    attributes: Callable[[SourceT], dict[str, Any]] = lambda _: {}


@dataclass(frozen=True, kw_only=True)
class NestboxHostDescription(NestboxSensorDescription[Payload]):
    """A sensor of the app as a whole."""

    available: Callable[[Payload], bool] = lambda payload: payload.status is not None


def _from_status[ValueT](
    value: Callable[[Status], ValueT],
) -> Callable[[Payload], ValueT | None]:
    """Take a value from the status, where there is one."""
    return lambda payload: value(payload.status) if payload.status else None


def _time_text(time: datetime | None) -> str | None:
    """Write a time as Nestbox does."""
    if time is None:
        return None
    return time.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _summary(payload: Payload) -> Value:
    if not payload.installed:
        return "not_set_up"
    if payload.status is None:
        return "not_running"
    return payload.status.summary


def _summary_attributes(payload: Payload) -> dict[str, Any]:
    if not payload.installed:
        return {"reason": "Nestbox is not set up: open its panel"}
    if (status := payload.status) is None:
        return {"reason": "nestbox status gave no answer"}
    return {
        "reason": status.reason or "",
        "nestbox_version": status.nestbox_version,
        "claude_code_version": status.claude_code_version,
        "schema_supported": status.schema == 1,
    }


def _briefs(status: Status) -> list[str]:
    """Return the texts of the events that need the user, as many as fit."""
    briefs = []
    size = 2
    for event in status.events or ():
        if not event.needs_user:
            continue
        brief = f"{event.folder}: {event.brief}" if event.folder else event.brief
        length = len(json.dumps(brief, ensure_ascii=False).encode()) + 1
        if size + length <= BRIEFS_SIZE:
            briefs.append(brief)
            size += length
    return briefs


def _count_events(status: Status) -> int | None:
    if status.events is None:
        return None
    return sum(event.needs_user for event in status.events)


def _count_sessions(*activities: str) -> Callable[[Status], int | None]:
    """Count the folders' sessions that do one of these."""

    def count(status: Status) -> int | None:
        if status.folders is None:
            return None
        return sum(
            session.activity in activities
            for folder in status.folders
            for session in folder.sessions or ()
        )

    return count


def _session_row(session: Session) -> dict[str, Any]:
    return {
        "title": session.title,
        "address": session.address,
        "folder": session.folder,
        "activity": session.activity,
        "model": session.model,
        "context_percent": session.context_percent,
        "started_at": _time_text(session.started_at),
    }


# The sensors the app writes itself without an integration; it lists the ids it uses.
WRITTEN_BY_THE_APP = (
    NestboxHostDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=HOST_STATES,
        available=lambda _: True,
        value=_summary,
        attributes=_summary_attributes,
    ),
    NestboxHostDescription(
        key="login",
        device_class=SensorDeviceClass.ENUM,
        options=["valid", "invalid"],
        value=_from_status(lambda status: status.login),
    ),
    NestboxHostDescription(
        key="events_open",
        value=_from_status(_count_events),
        attributes=lambda payload: {
            "briefs": _briefs(payload.status) if payload.status else []
        },
    ),
    NestboxHostDescription(
        key="sessions_waiting", value=_from_status(_count_sessions("waiting"))
    ),
    NestboxHostDescription(
        key="run",
        device_class=SensorDeviceClass.ENUM,
        options=["idle", "running"],
        available=lambda payload: payload.runs.enabled,
        value=lambda payload: "running" if payload.runs.running else "idle",
        attributes=lambda payload: {
            "running": payload.runs.running,
            "queued": payload.runs.queued,
        },
    ),
)

# The sensors only the integration has.
MORE = (
    NestboxHostDescription(
        key="sessions_working", value=_from_status(_count_sessions(*WORKING))
    ),
    NestboxHostDescription(
        key="pending_changes",
        value=_from_status(lambda status: status.pending_changes),
    ),
    NestboxHostDescription(
        key="messages_left_unread",
        value=_from_status(lambda status: status.messages_left_unread),
    ),
    NestboxHostDescription(
        key="login_expires",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda payload: payload.login.expires_earlier if payload.login else None,
    ),
    NestboxHostDescription(
        key="last_backup",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=lambda payload: payload.backup.last_at if payload.backup else None,
        attributes=lambda payload: {
            "result": payload.backup.last_result if payload.backup else None
        },
    ),
    NestboxHostDescription(
        key="nestbox_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=_from_status(lambda status: status.nestbox_version),
    ),
    NestboxHostDescription(
        key="claude_code_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value=_from_status(lambda status: status.claude_code_version),
    ),
    NestboxHostDescription(
        key="sessions",
        entity_registry_enabled_default=False,
        value=lambda payload: (
            None if payload.sessions is None else len(payload.sessions)
        ),
        attributes=lambda payload: {
            "sessions": [_session_row(session) for session in payload.sessions or ()]
        },
    ),
)

FOLDER = NestboxSensorDescription[Folder](
    key="folder",
    device_class=SensorDeviceClass.ENUM,
    options=FOLDER_STATES,
    value=lambda folder: folder.state,
    attributes=lambda folder: {
        "folder": folder.short,
        "reason": folder.reason or "",
        "sessions": None if folder.sessions is None else len(folder.sessions),
        "needs_restart": folder.needs_restart,
        "pending_version": folder.pending_version,
        "expires": _time_text(folder.expires_at),
    },
)
MEMORY = NestboxSensorDescription[Folder](
    key="memory",
    device_class=SensorDeviceClass.DATA_SIZE,
    native_unit_of_measurement=UnitOfInformation.MEBIBYTES,
    state_class=SensorStateClass.MEASUREMENT,
    entity_category=EntityCategory.DIAGNOSTIC,
    entity_registry_enabled_default=False,
    value=lambda folder: folder.memory_mb,
)
USAGE = NestboxSensorDescription[Quota](
    key="usage",
    native_unit_of_measurement=PERCENTAGE,
    state_class=SensorStateClass.MEASUREMENT,
    value=lambda quota: quota.percent,
    attributes=lambda quota: {
        "resets_at": _time_text(quota.resets_at),
        "severity": quota.severity,
    },
)
RESET = NestboxSensorDescription[Quota](
    key="reset",
    device_class=SensorDeviceClass.TIMESTAMP,
    entity_category=EntityCategory.DIAGNOSTIC,
    entity_registry_enabled_default=False,
    value=lambda quota: quota.resets_at,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NestboxConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Let the app's data say which sensors there are."""
    hub = entry.runtime_data
    hub.async_add_platform(
        lambda payload: dict(_wanted(hub, payload)), async_add_entities
    )


def _wanted(
    hub: NestboxHub, payload: Payload
) -> Iterator[tuple[str, Callable[[], NestboxEntity]]]:
    """Name the sensors the app's data ask for."""
    written = {ID_START + sensor.key: sensor for sensor in WRITTEN_BY_THE_APP}
    for ref in payload.entities:
        if ref.folder is not None:
            for folder_sensor in (FOLDER, MEMORY):
                yield (
                    unique_id(hub.slug, folder_sensor.key, ref.folder),
                    partial(
                        NestboxFolderSensor,
                        hub,
                        folder_sensor,
                        ref.folder,
                        _sibling(ref, FOLDER.key, folder_sensor.key),
                    ),
                )
        elif ref.kind is not None:
            for usage_sensor in (USAGE, RESET):
                yield (
                    unique_id(hub.slug, _usage_key(usage_sensor, ref)),
                    partial(
                        NestboxUsageSensor,
                        hub,
                        usage_sensor,
                        ref,
                        _sibling(ref, USAGE.key, usage_sensor.key),
                    ),
                )
        elif sensor := written.get(ref.entity_id):
            yield (
                unique_id(hub.slug, sensor.key),
                partial(NestboxHostSensor, hub, sensor, ref.entity_id),
            )
    if payload.status is not None:
        for sensor in MORE:
            yield (
                unique_id(hub.slug, sensor.key),
                partial(NestboxHostSensor, hub, sensor, ID_START + sensor.key),
            )


def _sibling(ref: EntityRef, key: str, sibling: str) -> str:
    """Return the id the app uses, with another sensor's key in the place of its own."""
    end = ref.entity_id.removeprefix(ID_START).removeprefix(f"{key}_")
    return ref.entity_id if key == sibling else f"{ID_START}{sibling}_{end}"


def _usage_key(sensor: NestboxSensorDescription[Quota], ref: EntityRef) -> str:
    return f"{sensor.key}_{limit_name(ref.kind, ref.scope)}"


class NestboxSensor[SourceT](NestboxEntity, SensorEntity):
    """A sensor of a part of the app's data."""

    entity_description: NestboxSensorDescription[SourceT]

    @property
    def source(self) -> SourceT | None:
        """Return the sensor's part of the app's data, if it is there."""
        raise NotImplementedError

    @property
    @override
    def native_value(self) -> Value:
        """Return the value; a word that is not known is no value."""
        if (source := self.source) is None:
            return None
        value = self.entity_description.value(source)
        options = self.entity_description.options
        return None if options is not None and value not in options else value

    @property
    @override
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Return what belongs to the value."""
        if (source := self.source) is None:
            return None
        return self.entity_description.attributes(source)


class NestboxHostSensor(NestboxSensor[Payload]):
    """A sensor of the app as a whole."""

    entity_description: NestboxHostDescription
    # The list of the sessions changes all the time.
    _unrecorded_attributes = frozenset({"sessions"})

    def __init__(
        self, hub: NestboxHub, description: NestboxHostDescription, asked_id: str
    ) -> None:
        """Make the sensor of the description."""
        super().__init__(hub, description.key, asked_id=asked_id)
        self.entity_description = description
        self._attr_translation_key = description.key

    @property
    @override
    def source(self) -> Payload | None:
        """Return all of the app's data."""
        return self.hub.data

    @property
    @override
    def available(self) -> bool:
        """Return whether the part of the data the sensor shows was read."""
        return (
            super().available
            and self.hub.data is not None
            and self.entity_description.available(self.hub.data)
        )


class NestboxFolderSensor(NestboxSensor[Folder]):
    """A sensor of one folder."""

    def __init__(
        self,
        hub: NestboxHub,
        description: NestboxSensorDescription[Folder],
        folder: str,
        asked_id: str,
    ) -> None:
        """Make the folder's sensor of the description."""
        super().__init__(hub, description.key, folder, asked_id=asked_id)
        self.entity_description = description
        self._attr_translation_key = description.key
        self._attr_translation_placeholders = {"folder": folder}

    @property
    @override
    def source(self) -> Folder | None:
        """Return the folder, found by its name."""
        status = self.hub.data.status if self.hub.data else None
        folders = (status.folders if status else None) or ()
        return next((item for item in folders if item.short == self.folder), None)

    @property
    @override
    def available(self) -> bool:
        """Return whether the folder is in the app's data."""
        return super().available and self.source is not None


class NestboxUsageSensor(NestboxSensor[Quota]):
    """A sensor of one usage limit."""

    # The limits with a name of their own: what they are called, and whether by a scope.
    NAMED = frozenset(
        {("session", False), ("weekly_all", False), ("weekly_scoped", True)}
    )

    def __init__(
        self,
        hub: NestboxHub,
        description: NestboxSensorDescription[Quota],
        ref: EntityRef,
        asked_id: str,
    ) -> None:
        """Make the limit's sensor of the description."""
        super().__init__(hub, _usage_key(description, ref), asked_id=asked_id)
        self.entity_description = description
        self._limit = (ref.kind, ref.scope)
        if (ref.kind, ref.scope is not None) in self.NAMED:
            self._attr_translation_key = f"{description.key}_{ref.kind}"
        else:
            self._attr_translation_key = f"{description.key}_other"
        self._attr_translation_placeholders = {
            "limit": " ".join(filter(None, self._limit)),
            "scope": ref.scope or "",
        }

    @property
    @override
    def source(self) -> Quota | None:
        """Return the limit from the newest reading, if it brought figures."""
        usage = self.hub.data.usage if self.hub.data else None
        if usage is None or not usage.read:
            return None
        return next(
            (item for item in usage.quotas if (item.kind, item.scope) == self._limit),
            None,
        )

    @property
    @override
    def available(self) -> bool:
        """Return whether Nestbox answered; without a reading the value is unknown."""
        data = self.hub.data
        return super().available and data is not None and data.status is not None

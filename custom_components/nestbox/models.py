"""The data the app sends, protocol 1.

Each part holds one answer of Nestbox, `nestbox <command> --json`, whose form Nestbox
documents in docs/json.md. Fields are only added there: one that is not known here is
ignored, and one that could not be read is None.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
import re
from typing import Any

from awesomeversion import AwesomeVersion, AwesomeVersionException
from homeassistant.util import dt as dt_util
from homeassistant.util.json import JsonValueType

from .const import PROTOCOL

ENTITY_ID = re.compile(r"sensor\.nestbox_[a-z0-9_]+")

# Nestbox's text for a value it could not read, whatever the value's type.
UNREAD = "unknown"


class PayloadError(ValueError):
    """The data have no frame that can be read."""


class ProtocolError(PayloadError):
    """The data are of another protocol."""

    def __init__(self, protocol: int, slug: str | None) -> None:
        """Note the protocol, and the app that sent the data."""
        super().__init__(f"protocol: {PROTOCOL} is needed, not {protocol}")
        self.protocol = protocol
        self.slug = slug


@dataclass(frozen=True)
class AppInfo:
    """The app that sent the data."""

    slug: str
    version: str
    # The account the first app made this app for; "" for a first app.
    account: str = ""


@dataclass(frozen=True)
class Copy:
    """The files of a further account's app, as the first app placed them."""

    name: str
    # The app's id at the Supervisor: local_ and the slug in its files.
    slug: str
    # unchanged, or changed by hand (then it is not renewed).
    files: str
    version: str


@dataclass(frozen=True)
class Accounts:
    """Further accounts: whether this app adds them, and the files of their apps."""

    can_add: bool
    copies: tuple[Copy, ...]


@dataclass(frozen=True)
class RequestDone:
    """The app's result of one of the integration's requests."""

    id: str
    status: str
    message: str
    # The slug of the app whose files were placed.
    slug: str | None


@dataclass(frozen=True)
class EntityRef:
    """An entity id the app uses, and the folder or usage limit it belongs to."""

    entity_id: str
    folder: str | None
    kind: str | None
    scope: str | None


@dataclass(frozen=True)
class Runs:
    """The runs of `claude -p` that Home Assistant asked for."""

    enabled: bool
    running: int
    queued: int


@dataclass(frozen=True)
class Session:
    """An active session; in a folder's list only some fields are given."""

    id: str | None
    title: str | None
    address: str | None
    folder: str | None
    activity: str | None
    model: str | None
    context_percent: float | None
    started_at: datetime | None

    def as_row(self) -> dict[str, JsonValueType]:
        """Return the session as users are told of it."""
        return {
            "title": self.title,
            "address": self.address,
            "folder": self.folder,
            "activity": self.activity,
            "model": self.model,
            "context_percent": self.context_percent,
            "started_at": time_text(self.started_at),
        }


@dataclass(frozen=True)
class Folder:
    """A folder, with the state of its service."""

    short: str
    state: str | None
    reason: str | None
    sessions: tuple[Session, ...] | None
    needs_restart: bool | None
    pending_version: str | None
    expires_at: datetime | None
    memory_mb: float | None


@dataclass(frozen=True)
class Event:
    """An open event."""

    id: str | None
    code: str | None
    folder: str
    what: str
    todo: str
    brief: str
    needs_user: bool
    started_at: datetime | None


@dataclass(frozen=True)
class Status:
    """The host, its folders and its open events."""

    schema: int | None
    summary: str | None
    reason: str | None
    nestbox_version: str | None
    claude_code_version: str | None
    login: str | None
    login_expires: datetime | None
    messages_left_unread: int | None
    pending_changes: int | None
    folders: tuple[Folder, ...] | None
    events: tuple[Event, ...] | None


@dataclass(frozen=True)
class Backup:
    """The last backup, if there was one."""

    last_at: datetime | None
    last_result: str | None


@dataclass(frozen=True)
class Quota:
    """A usage limit of the account."""

    kind: str
    scope: str | None
    percent: float | None
    resets_at: datetime | None
    severity: str | None


@dataclass(frozen=True)
class Usage:
    """The newest usage reading; `read` is false when it could not be read."""

    read: bool
    quotas: tuple[Quota, ...]


@dataclass(frozen=True)
class Payload:
    """Everything the app sends in one round."""

    app: AppInfo
    # The oldest integration the app works with in full.
    min_integration: str | None
    # The version of the integration's files, when the app has put them here.
    placed_integration: str | None
    installed: bool
    stopping: bool
    status: Status | None
    sessions: tuple[Session, ...] | None
    backup: Backup | None
    usage: Usage | None
    runs: Runs
    actions: frozenset[str]
    entities: tuple[EntityRef, ...]
    accounts: Accounts = Accounts(can_add=False, copies=())
    requests_done: tuple[RequestDone, ...] = ()

    def without_titles(self) -> Payload:
        """Return the data without the titles of the sessions."""
        if self.sessions is None:
            return self
        return replace(
            self,
            sessions=tuple(replace(session, title=None) for session in self.sessions),
        )


def is_older(version: str | None, needed: str | None) -> bool:
    """Return whether a version is below the one that is needed, as far as both tell."""
    if not version or not needed:
        return False
    try:
        return AwesomeVersion(version) < AwesomeVersion(needed)
    except AwesomeVersionException:
        return False


def time_text(time: datetime | None) -> str | None:
    """Write a time as Nestbox does."""
    if time is None:
        return None
    return time.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_payload(raw: dict[str, Any]) -> Payload:
    """Read the data; only a frame or an entity id that cannot be read is an error."""
    protocol = raw.get("protocol")
    if type(protocol) is not int:
        raise PayloadError("protocol: a number is needed")
    app = _object(raw.get("app"))
    slug = _string(app.get("slug"))
    if protocol != PROTOCOL:
        raise ProtocolError(protocol, slug)
    if not slug:
        raise PayloadError("app.slug: a text is needed")
    installed = _boolean(raw.get("installed"))
    if installed is None:
        raise PayloadError("installed: true or false is needed")
    actions = raw.get("actions")
    return Payload(
        app=AppInfo(
            slug, _string(app.get("version")) or "", _string(app.get("account")) or ""
        ),
        min_integration=_string(raw.get("min_integration")),
        placed_integration=_string(raw.get("placed_integration")),
        installed=installed,
        stopping=_boolean(raw.get("stopping")) or False,
        status=_status(raw.get("status")),
        sessions=_rows(_object(raw.get("sessions")).get("sessions"), _session),
        backup=_backup(raw.get("backup")),
        usage=_usage(raw.get("usage")),
        runs=_runs(_object(raw.get("runs"))),
        actions=frozenset(
            action
            for action in (actions if isinstance(actions, list) else [])
            if isinstance(action, str)
        ),
        entities=_entities(raw.get("entities")),
        accounts=_accounts(raw.get("accounts")),
        requests_done=_rows(raw.get("requests_done"), _request_done) or (),
    )


def _accounts(value: Any) -> Accounts:
    row = _object(value)
    return Accounts(
        can_add=_boolean(row.get("can_add")) or False,
        copies=_rows(row.get("copies"), _copy) or (),
    )


def _copy(row: dict[str, Any]) -> Copy | None:
    name, slug = _string(row.get("name")), _string(row.get("slug"))
    if not name or not slug:
        return None
    return Copy(
        name,
        f"local_{slug}",
        _string(row.get("files")) or "changed",
        _string(row.get("version")) or "",
    )


def _request_done(row: dict[str, Any]) -> RequestDone | None:
    request_id, status = _string(row.get("id")), _string(row.get("status"))
    if not request_id or not status:
        return None
    return RequestDone(
        request_id, status, _string(row.get("message")) or "", _string(row.get("slug"))
    )


def _entities(value: Any) -> tuple[EntityRef, ...]:
    """Read the entity ids of the app, each once."""
    if not isinstance(value, list):
        raise PayloadError("entities: a list is needed")
    refs: dict[str, EntityRef] = {}
    for row in value:
        entity_id = _string(_object(row).get("entity_id"))
        if entity_id is None or not ENTITY_ID.fullmatch(entity_id):
            raise PayloadError("entities: an entity_id is not one of Nestbox's")
        refs.setdefault(
            entity_id,
            EntityRef(
                entity_id,
                _string(row.get("folder")),
                _string(row.get("kind")),
                _string(row.get("scope")),
            ),
        )
    return tuple(refs.values())


def _status(value: Any) -> Status | None:
    if not isinstance(value, dict):
        return None
    host = _object(value.get("host"))
    claude_code = _object(host.get("claude_code"))
    login = _first(host.get("logins"))
    return Status(
        schema=_count(value.get("schema")),
        summary=_text(host.get("summary")),
        reason=_text(claude_code.get("reason")),
        nestbox_version=_text(host.get("nestbox_version")),
        claude_code_version=_text(claude_code.get("version")),
        login=_text(login.get("state")),
        login_expires=_time(_object(login.get("expires")).get("earlier")),
        messages_left_unread=_count(_object(host.get("unread_messages")).get("count")),
        # Nestbox leaves the field out when it is 0.
        pending_changes=_count(value.get("pending_changes", 0)),
        folders=_rows(value.get("folders"), _folder),
        events=_rows(value.get("events"), _event),
    )


def _folder(row: dict[str, Any]) -> Folder | None:
    short = _string(row.get("short"))
    if short is None:
        return None
    sessions = row.get("sessions")
    return Folder(
        short=short,
        state=_text(row.get("state")),
        reason=_text(row.get("reason")),
        sessions=()
        if sessions is None
        else _rows(sessions, lambda session: _session({"folder": short} | session)),
        needs_restart=_boolean(row.get("needs_restart")),
        pending_version=_text(row.get("pending_version")),
        expires_at=_time(_object(row.get("expires")).get("at")),
        memory_mb=_number(row.get("memory_mb")),
    )


def _session(row: dict[str, Any]) -> Session:
    return Session(
        id=_string(row.get("id")),
        title=_text(row.get("title")),
        address=_text(row.get("address")),
        folder=_string(row.get("folder")),
        activity=_text(row.get("activity")),
        model=_text(row.get("model")),
        context_percent=_number(_object(row.get("context")).get("percent")),
        started_at=_time(row.get("started_at")),
    )


def _event(row: dict[str, Any]) -> Event:
    return Event(
        id=_string(row.get("id")),
        code=_string(row.get("code")),
        folder=_string(row.get("folder")) or "",
        what=_string(row.get("what")) or "",
        todo=_string(row.get("todo")) or "",
        brief=_string(row.get("brief")) or "",
        needs_user=row.get("needs_user") is True,
        started_at=_time(row.get("started_at")),
    )


def _backup(value: Any) -> Backup | None:
    if not isinstance(value, dict):
        return None
    last = _object(value.get("last"))
    return Backup(_time(last.get("at")), _text(last.get("result")))


def _usage(value: Any) -> Usage | None:
    if not isinstance(value, dict):
        return None
    record = _first(value.get("records"))
    quotas = _rows(record.get("quotas"), _quota)
    return Usage(
        read=record.get("state") == "ok" and quotas is not None, quotas=quotas or ()
    )


def _quota(row: dict[str, Any]) -> Quota | None:
    kind = _string(row.get("kind"))
    if kind is None:
        return None
    return Quota(
        kind=kind,
        scope=_string(row.get("scope")),
        percent=_number(row.get("percent")),
        resets_at=_time(row.get("resets_at")),
        severity=_text(row.get("severity")),
    )


def _runs(value: dict[str, Any]) -> Runs:
    return Runs(
        enabled=value.get("enabled") is True,
        running=_count(value.get("running")) or 0,
        queued=_count(value.get("queued")) or 0,
    )


def _rows[RowT](
    value: Any, parse: Callable[[dict[str, Any]], RowT | None]
) -> tuple[RowT, ...] | None:
    """Read a list, or nothing of it: with a row missing it is not the full list."""
    if not isinstance(value, list):
        return None
    rows: list[RowT] = []
    for row in value:
        if not isinstance(row, dict) or (parsed := parse(row)) is None:
            return None
        rows.append(parsed)
    return tuple(rows)


def _first(value: Any) -> dict[str, Any]:
    """Return the first object of a list, or an empty one."""
    return _object(value[0]) if isinstance(value, list) and value else {}


def _object(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _string(value: Any) -> str | None:
    """Return a text that is a name or a sentence: it may be the word `unknown`."""
    return value if isinstance(value, str) else None


def _text(value: Any) -> str | None:
    """Return a text that may be missing."""
    return None if value == UNREAD else _string(value)


def _boolean(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _count(value: Any) -> int | None:
    number = _number(value)
    return number if isinstance(number, int) else None


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        time = dt_util.parse_datetime(value)
    except ValueError:
        return None
    return time if time is not None and time.tzinfo is not None else None

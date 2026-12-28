"""Tests of reading what the app sends."""

from datetime import UTC, datetime
from typing import Any

import pytest

from custom_components.nestbox.models import (
    AppInfo,
    Backup,
    EntityRef,
    PayloadError,
    ProtocolError,
    Quota,
    Runs,
    is_older,
    parse_payload,
)

from .common import APP_VERSION, INTEGRATION_VERSION, load_payload


def test_full_payload() -> None:
    """Every part of the app's data is read."""
    payload = parse_payload(load_payload())
    assert payload.app == AppInfo("44225ccf_nestbox", APP_VERSION)
    assert payload.installed
    assert not payload.stopping
    assert payload.runs == Runs(enabled=True, running=1, queued=2)
    assert payload.actions == {"restart_folder"}
    assert payload.min_integration == INTEGRATION_VERSION
    assert payload.placed_integration is None
    assert payload.backup == Backup(datetime(2026, 12, 24, 3, 30, tzinfo=UTC), "ok")

    status = payload.status
    assert status
    assert status.schema == 1
    assert status.summary == "needs_action"
    assert status.reason == ""
    assert status.nestbox_version == "0.2.3"
    assert status.claude_code_version == "2.1.352"
    assert status.login == "valid"
    assert status.login_expires == datetime(2027, 1, 10, 6, tzinfo=UTC)
    assert status.messages_left_unread == 2
    assert status.pending_changes == 1
    assert status.folders
    entry, work = status.folders
    assert entry.short == "entry"
    assert entry.memory_mb == 412
    assert entry.sessions
    assert [session.activity for session in entry.sessions] == ["waiting", "turn"]
    assert entry.sessions[0].folder == "entry"
    assert work.short == 'my "work" \u00e9'
    assert (work.state, work.reason) == ("needs_action", "login_invalid")
    assert work.needs_restart
    assert work.pending_version == "2.1.352"
    assert work.expires_at == datetime(2026, 12, 31, 9, 30, tzinfo=UTC)
    assert work.memory_mb is None
    assert status.events
    assert [event.id for event in status.events] == ["evt-7", "evt-8", "evt-9"]
    assert [event.needs_user for event in status.events] == [True, False, True]

    assert payload.sessions
    assert payload.sessions[0].model == "claude-opus-5"
    assert payload.sessions[0].context_percent == 42
    assert payload.sessions[0].started_at == datetime(2026, 12, 24, 7, 30, tzinfo=UTC)
    assert payload.sessions[1].context_percent is None

    assert payload.usage
    assert payload.usage.quotas[0] == Quota(
        kind="session",
        scope=None,
        percent=12.5,
        resets_at=datetime(2026, 12, 24, 14, tzinfo=UTC),
        severity="normal",
    )
    assert payload.entities[4] == EntityRef(
        "sensor.nestbox_folder_entry", "entry", None, None
    )
    assert payload.entities[8] == EntityRef(
        "sensor.nestbox_usage_weekly_scoped_opus", None, "weekly_scoped", "Opus"
    )


@pytest.mark.parametrize("name", ["payload_no_status", "payload_not_set_up"])
def test_parts_may_be_null(name: str) -> None:
    """The app sends null for each part it could not read."""
    payload = parse_payload(load_payload(name))
    assert payload.status is None
    assert payload.sessions is None
    assert payload.backup is None
    assert payload.usage is None


@pytest.mark.parametrize("part", ["status", "sessions", "backup", "usage"])
@pytest.mark.parametrize("value", ["unknown", 7, [], True])
def test_unreadable_part(part: str, value: Any) -> None:
    """A part that could not be read is as good as none."""
    payload = parse_payload(load_payload() | {part: value})
    assert getattr(payload, part) is None


def test_unread_values() -> None:
    """The text `unknown` stands for a value of any type."""
    raw = load_payload()
    status = raw["status"]
    status["host"] = dict.fromkeys(status["host"], "unknown")
    status["pending_changes"] = "unknown"
    status["folders"][0] = dict.fromkeys(status["folders"][0], "unknown")
    status["events"] = "unknown"
    raw["backup"].pop("last")
    raw["sessions"]["sessions"][0]["started_at"] = "soon"
    raw["sessions"]["sessions"][1]["started_at"] = "2026-13-41T09:30:00Z"

    payload = parse_payload(raw)
    assert payload.status
    assert payload.status.summary is None
    assert payload.status.login is None
    assert payload.status.login_expires is None
    assert payload.status.messages_left_unread is None
    assert payload.status.pending_changes is None
    assert payload.status.claude_code_version is None
    assert payload.status.events is None
    assert payload.status.folders
    # A folder may be called so.
    assert payload.status.folders[0].short == "unknown"
    assert payload.status.folders[0].state is None
    assert payload.status.folders[0].sessions is None
    assert payload.status.folders[0].memory_mb is None
    assert payload.backup == Backup(None, None)
    assert payload.sessions
    assert [session.started_at for session in payload.sessions] == [None, None]


def test_folder_list_with_a_broken_row() -> None:
    """A list with a row that cannot be read is not a full list."""
    raw = load_payload()
    raw["status"]["folders"][1] = {"state": "online"}
    payload = parse_payload(raw)
    assert payload.status
    assert payload.status.folders is None


def test_values_left_out() -> None:
    """Nestbox leaves out the number of changes when it is 0."""
    raw = load_payload()
    del raw["status"]["pending_changes"]
    raw["status"]["folders"][0]["sessions"] = None
    raw["usage"]["records"] = []
    payload = parse_payload(raw)
    assert payload.status
    assert payload.status.pending_changes == 0
    assert payload.status.folders
    assert payload.status.folders[0].sessions == ()
    assert payload.usage
    assert not payload.usage.read
    assert payload.usage.quotas == ()

    raw = load_payload()
    del raw["usage"]["records"][0]["quotas"][0]["kind"]
    payload = parse_payload(raw)
    assert payload.usage
    assert payload.usage.quotas == ()


def test_more_than_known() -> None:
    """New fields are ignored, new words are kept as they are."""
    raw = load_payload() | {"new": {"a": 1}}
    raw["status"]["folders"][0] |= {"state": "asleep", "new": 1}
    raw["usage"]["records"][0]["quotas"][0]["kind"] = "yearly"
    raw["entities"][0]["new"] = 1
    payload = parse_payload(raw)
    assert payload.status
    assert payload.status.folders
    assert payload.status.folders[0].state == "asleep"
    assert payload.usage
    assert payload.usage.quotas[0].kind == "yearly"


def test_repeated_entity_id() -> None:
    """Of two rows with one id the first counts."""
    raw = load_payload("payload_not_set_up")
    raw["entities"] *= 2
    assert len(parse_payload(raw).entities) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"protocol": None},
        {"protocol": "1"},
        {"protocol": True},
        {"app": None},
        {"app": {"slug": ""}},
        {"installed": None},
        {"entities": None},
        {"entities": ["sensor.nestbox_status"]},
        {"entities": [{"folder": "entry"}]},
        {"entities": [{"entity_id": "sensor.other"}]},
        {"entities": [{"entity_id": "sensor.nestbox_"}]},
        {"entities": [{"entity_id": "sensor.nestbox_a\n"}]},
        {"entities": [{"entity_id": "light.nestbox_status"}]},
        {"entities": [{"entity_id": "sensor.nestbox_Status"}]},
    ],
)
def test_refused_frame(change: dict[str, Any]) -> None:
    """Without its frame, or with a foreign id, the data are refused."""
    with pytest.raises(PayloadError):
        parse_payload(load_payload() | change)


def test_least_payload() -> None:
    """What the frame may lack has a harmless value."""
    payload = parse_payload(
        {"protocol": 1, "app": {"slug": "a_nestbox"}, "installed": True, "entities": []}
    )
    assert payload.app.version == ""
    assert not payload.stopping
    assert payload.runs == Runs(enabled=False, running=0, queued=0)
    assert payload.actions == frozenset()


def test_other_protocol() -> None:
    """Another protocol is told apart from data that cannot be read."""
    with pytest.raises(ProtocolError):
        parse_payload({"protocol": 2})


def test_unread_end_of_the_login() -> None:
    """Nestbox may know a login and not when it ends."""
    raw = load_payload()
    raw["status"]["host"]["logins"][0]["expires"]["earlier"] = "unknown"
    status = parse_payload(raw).status
    assert status
    assert (status.login, status.login_expires) == ("valid", None)


@pytest.mark.parametrize(
    ("version", "needed", "older"),
    [
        ("0.2.3.1", "0.4.1", True),
        ("0.4.0", "0.4.1", True),
        ("0.4.1", "0.4.1.1", True),
        ("0.4.1", "0.4.1", False),
        ("0.4.1.1", "0.4.1", False),
        ("0.5.0", "0.4.1.2", False),
        ("0.10.0", "0.9.3", False),
        ("1.0.0", "0.4.1", False),
        # What is not known is not held against anybody.
        ("", "0.4.1", False),
        (None, "0.4.1", False),
        ("0.4.1", None, False),
        ("mine", "0.4.1", False),
        ("0.4.1", "soon", False),
    ],
)
def test_older_versions(version: str | None, needed: str | None, older: bool) -> None:
    """The versions of the app and the integration go up in one row of numbers."""
    assert is_older(version, needed) is older

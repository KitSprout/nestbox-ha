"""What happened between two of the app's data."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .models import Event, Payload, Session

# The event entities, by their keys.
ATTENTION = "attention"
SESSION = "session"
RUN_FINISHED = "run_finished"

OPENED = "opened"
CLOSED = "closed"
WAITING = "waiting"
FINISHED = "finished"
# How a run ended, in the app's own words.
RUN_ENDS = (
    "ok",
    "error",
    "timeout",
    "busy",
    "disabled",
    "not_ready",
    "interrupted",
)

BUSY = ("turn", "background", "waiting")
IDLE = "idle"


@dataclass(frozen=True)
class Occurrence:
    """One thing that happened, for the event entity that tells of it."""

    entity: str
    type: str
    attributes: dict[str, Any]


@dataclass(frozen=True)
class Known:
    """What each part held when it was last read; None before its first reading."""

    # The attributes of the open events that need the user, by the events' ids.
    events: Mapping[str, dict[str, Any]] | None = None
    # What each session did, by its id.
    sessions: Mapping[str, str] | None = None


def diff(known: Known, payload: Payload) -> tuple[Known, tuple[Occurrence, ...]]:
    """Return what is known after the data, and what happened since before them.

    A part that was not read changes nothing. Its first reading is what the next ones
    are compared with: nothing happened in it.
    """
    occurrences: list[Occurrence] = []
    events = known.events
    if payload.status is not None and payload.status.events is not None:
        events = _open_events(payload.status.events)
        if known.events is not None:
            occurrences += _compare_events(known.events, events)
    sessions = known.sessions
    if payload.sessions is not None:
        sessions = _activities(known.sessions or {}, payload.sessions)
        if known.sessions is not None:
            occurrences += _compare_sessions(known.sessions, sessions, payload.sessions)
    return Known(events, sessions), tuple(occurrences)


def run_finished(data: Mapping[str, Any]) -> Occurrence | None:
    """Return the end of a run from the app's answer; none for an unknown one."""
    status = data.get("status")
    if status not in RUN_ENDS:
        return None
    return Occurrence(
        RUN_FINISHED,
        status,
        {"folder": data.get("folder"), "duration_s": data.get("duration_s")},
    )


def _open_events(events: tuple[Event, ...]) -> dict[str, dict[str, Any]]:
    return {
        event.id: {
            "code": event.code,
            "folder": event.folder,
            "what": event.what,
            "todo": event.todo,
        }
        for event in events
        if event.needs_user and event.id is not None
    }


def _compare_events(
    before: Mapping[str, dict[str, Any]], now: Mapping[str, dict[str, Any]]
) -> list[Occurrence]:
    """Return what closed, then what opened."""
    return [
        Occurrence(ATTENTION, kind, attributes)
        for kind, events, others in ((CLOSED, before, now), (OPENED, now, before))
        for event_id, attributes in events.items()
        if event_id not in others
    ]


def _activities(
    before: Mapping[str, str], sessions: tuple[Session, ...]
) -> dict[str, str]:
    """Return what each session does; one that cannot be read does what it did."""
    return {
        session.id: activity
        for session in sessions
        if session.id is not None
        and (activity := session.activity or before.get(session.id)) is not None
    }


def _compare_sessions(
    before: Mapping[str, str], now: Mapping[str, str], sessions: tuple[Session, ...]
) -> list[Occurrence]:
    """Return the sessions that wait for the user now, and those that are done.

    The app looks every 30 seconds, so the steps in between may be missing.
    """
    occurrences = []
    for session in sessions:
        if session.id is None or session.id not in now:
            continue
        last, activity = before.get(session.id), now[session.id]
        if activity == WAITING and last != WAITING:
            kind = WAITING
        elif activity == IDLE and last in BUSY:
            kind = FINISHED
        else:
            continue
        occurrences.append(
            Occurrence(
                SESSION,
                kind,
                {
                    "folder": session.folder,
                    "title": session.title,
                    "address": session.address,
                },
            )
        )
    return occurrences

"""What one Nestbox app sent, for the entities that show it."""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import asdict
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, Context, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.util.ulid import ulid_now

from .accounts import AccountUpdates
from .app import account_of
from .const import (
    CONF_SESSION_TITLES,
    CONF_SLUG,
    DOMAIN,
    EVENT_POKE,
    EVENT_RUN_DONE,
    ID_PREFIX,
    LOGGER,
    SILENCE_LIMIT,
)
from .differ import Known, Occurrence, diff, run_finished
from .entity import FOLDER_KEYS, LIMIT_KEYS, NestboxEntity, limit_name, unique_id
from .issues import NestboxIssues
from .models import Payload, RequestDone
from .takeover import (
    HandOver,
    async_clear_foreign_state,
    async_hand_over,
    async_prepare,
)

type NestboxConfigEntry = ConfigEntry[NestboxHub]

# The entities a platform has for the app's data: how to make each, by its unique id.
type Wanted = Mapping[str, Callable[[], NestboxEntity]]


STORAGE_VERSION = 1


def known_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return where an entry keeps what was known, so that a restart repeats nothing."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")


class NestboxHub:
    """The app of one entry: its newest data, and the entities made for them."""

    def __init__(self, hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
        """Start without data: the app sends them."""
        self.hass = hass
        self.entry = entry
        self.slug: str = entry.data[CONF_SLUG]
        # The account of an app that a first app made, "" for a first app; it is in the ids.
        self.account = account_of(self.slug)
        self.id_start = ID_PREFIX + (f"{self.account}_" if self.account else "")
        # A first app makes the apps of further accounts; this updates them after it.
        self.accounts = None if self.account else AccountUpdates(hass, entry)
        self.shows_titles: bool = entry.options.get(CONF_SESSION_TITLES, True)
        self.issues = NestboxIssues(hass, entry)
        self.data: Payload | None = None
        # The names of the folders, as they were read last.
        self.folders: tuple[str, ...] | None = None
        # Whether the data are current.
        self.available = False
        self._cancel_silence: CALLBACK_TYPE | None = None
        self.entities: dict[str, NestboxEntity] = {}
        self._platforms: list[
            tuple[Callable[[Payload], Wanted], AddConfigEntryEntitiesCallback]
        ] = []
        self._listeners: list[CALLBACK_TYPE] = []
        # What happened: what was known before, what is still to be told, and to whom.
        self._store = known_store(hass, entry.entry_id)
        self._known = Known()
        self._untold: list[Occurrence] = []
        self._reports: dict[str, Callable[[Occurrence], None]] = {}
        # Those that wait for the app's answer to a request.
        self._waiting: set[asyncio.Future[Mapping[str, Any]]] = set()
        # What the app is asked in the answer to its data, and who waits for each result.
        self._asked: dict[str, dict[str, Any]] = {}
        self._results: dict[str, asyncio.Future[RequestDone]] = {}

    async def async_open(self) -> None:
        """Take up what was known, and listen for the ends of runs."""
        if known := await self._store.async_load():
            self._known = Known(**known)
        self.entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_RUN_DONE, self._async_note_run)
        )
        self.entry.async_on_unload(
            self.hass.bus.async_listen(
                EVENT_HOMEASSISTANT_STOP, self._async_end_requests
            )
        )
        self.issues.async_open()

    @callback
    def async_add_platform(
        self,
        wanted: Callable[[Payload], Wanted],
        async_add_entities: AddConfigEntryEntitiesCallback,
    ) -> None:
        """Let a platform say which entities the app's data ask for."""
        self._platforms.append((wanted, async_add_entities))

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Call the listener after each data; return what ends that."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_forget(self, entity: NestboxEntity) -> None:
        """Drop an entity that was removed."""
        self.entities = {
            known_as: known
            for known_as, known in self.entities.items()
            if known is not entity
        }

    @callback
    def async_close(self) -> None:
        """Wait for no more data and no answer, and close the repairs."""
        self._async_end_wait()
        self._async_end_requests()
        self.issues.async_close()

    def error(self, key: str, **names: str) -> HomeAssistantError:
        """Return the error that tells a user why this app is not asked."""
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={"app": self.entry.title, **names},
        )

    async def async_request(
        self,
        request: str,
        answer: str,
        data: Mapping[str, Any],
        limit: float,
        context: Context | None,
    ) -> Mapping[str, Any] | None:
        """Ask the app by an event; return its answer, or None without one in time."""
        # The app listens a while after it, or Home Assistant, has started.
        if not self.hass.bus.async_listeners().get(request):
            raise self.error("not_listening")
        request_id = ulid_now()
        waiting: asyncio.Future[Mapping[str, Any]] = self.hass.loop.create_future()

        @callback
        def take(event: Event[dict[str, Any]]) -> None:
            app = event.data.get("app")
            # An app too old to send data does not name itself in its answers either.
            ours = app == self.slug or (app is None and self.data is None)
            if ours and event.data.get("id") == request_id and not waiting.done():
                waiting.set_result(event.data)

        self._waiting.add(waiting)
        end = self.hass.bus.async_listen(answer, take)
        try:
            self.hass.bus.async_fire(
                request, {"id": request_id, "app": self.slug, **data}, context=context
            )
            async with asyncio.timeout(limit):
                return await waiting
        except TimeoutError:
            return None
        finally:
            end()
            self._waiting.discard(waiting)

    @property
    def asked(self) -> list[dict[str, Any]]:
        """Return what the app is asked in the answer to its data."""
        return list(self._asked.values())

    async def async_ask(
        self, op: str, data: Mapping[str, Any], limit: float
    ) -> RequestDone | None:
        """Ask the app in the answer to its data; return its result, or None in time.

        Only the integration answers the app's data, so nothing else can ask this way.
        The app is told by an event to send its data at once.
        """
        request_id = ulid_now()
        result: asyncio.Future[RequestDone] = self.hass.loop.create_future()
        self._asked[request_id] = {"id": request_id, "op": op, **data}
        self._results[request_id] = result
        try:
            self.hass.bus.async_fire(EVENT_POKE, {"app": self.slug})
            async with asyncio.timeout(limit):
                return await result
        except TimeoutError:
            return None
        finally:
            del self._asked[request_id], self._results[request_id]

    @callback
    def _async_take_results(self, payload: Payload) -> None:
        """Hand the app's results to those who wait for them; follow its accounts."""
        if self.accounts is not None and payload.installed:
            self.accounts.async_take(payload)
        for done in payload.requests_done:
            if (result := self._results.get(done.id)) and not result.done():
                result.set_result(done)

    @callback
    def _async_end_requests(self, _stop: Event | None = None) -> None:
        """Let nobody wait for an answer that will not be heard any more."""
        for waiting in self._waiting:
            if not waiting.done():
                waiting.set_exception(self.error("wait_ended"))
        for result in self._results.values():
            if not result.done():
                result.set_exception(self.error("wait_ended"))

    @callback
    def async_report_to(
        self, entity: str, report: Callable[[Occurrence], None]
    ) -> CALLBACK_TYPE:
        """Tell an event entity what happens; return what ends that."""
        self._reports[entity] = report

        @callback
        def end() -> None:
            del self._reports[entity]

        return end

    @callback
    def _async_note_run(self, event: Event[dict[str, Any]]) -> None:
        """Note the end of a run of this app."""
        if event.data.get("app") == self.slug and (
            occurrence := run_finished(event.data)
        ):
            self._untold.append(occurrence)
            self._async_tell()

    @callback
    def _async_tell(self) -> None:
        """Tell the event entities what happened.

        Home Assistant's triggers pass over a change from unavailable, so it waits until
        the entities have shown their last state again.
        """
        if not self.available:
            return
        untold, self._untold = self._untold, []
        for occurrence in untold:
            if report := self._reports.get(occurrence.entity):
                report(occurrence)

    @callback
    def _async_end_wait(self) -> None:
        """Stop waiting for the app's silence."""
        if self._cancel_silence is not None:
            self._cancel_silence()
            self._cancel_silence = None

    @callback
    def _async_take(self, payload: Payload) -> None:
        """Keep the data, and note whether more are to come."""
        self._async_end_wait()
        before = self.data
        self.data = payload
        if payload.status is not None:
            folders = payload.status.folders
            self.folders = (
                None if folders is None else tuple(folder.short for folder in folders)
            )
        if payload.stopping:
            if self.available:
                LOGGER.info("%s stops: its entities are unavailable", self.entry.title)
            self.available = False
            return
        if before is not None and not self.available:
            LOGGER.info("%s sends data again", self.entry.title)
        self.available = True
        self._cancel_silence = async_call_later(
            self.hass, SILENCE_LIMIT, self._async_note_silence
        )

    @callback
    def _async_note_silence(self, _now: datetime) -> None:
        """Show nothing as current any more: the app was killed, or cannot send."""
        self._cancel_silence = None
        self.available = False
        LOGGER.info(
            "%s has sent no data for %s seconds: its entities are unavailable",
            self.entry.title,
            SILENCE_LIMIT,
        )
        self._async_notify()

    @callback
    def _async_notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    def _gone(self, payload: Payload) -> Callable[[str], bool]:
        """Return what tells the unique ids of folders and usage limits that went.

        Only a list that was read tells that. An empty one does not: the entry is always
        among the folders, and a reading without limits brought nothing.
        """
        left: dict[str, set[str]] = {}
        if payload.installed and payload.status and payload.status.folders:
            folders = {folder.short for folder in payload.status.folders}
            left |= dict.fromkeys(FOLDER_KEYS, folders)
        if payload.installed and payload.usage and payload.usage.read:
            limits = {
                limit_name(limit.kind, limit.scope) for limit in payload.usage.quotas
            }
            if limits:
                left |= dict.fromkeys(LIMIT_KEYS, limits)
        starts = {unique_id(self.slug, key, ""): names for key, names in left.items()}

        def gone(candidate: str) -> bool:
            return any(
                candidate.startswith(start)
                and candidate.removeprefix(start) not in names
                for start, names in starts.items()
            )

        return gone

    async def async_receive(self, payload: Payload) -> HandOver:
        """Take the app's data; add the entities they ask for, drop what they lack."""
        if not self.shows_titles:
            payload = payload.without_titles()
        self._async_take(payload)
        self._async_take_results(payload)
        self.issues.async_take(payload)
        before = self._known
        self._known, occurrences = diff(before, payload)
        self._untold += occurrences
        gone = self._gone(payload)
        for entry in er.async_entries_for_config_entry(
            er.async_get(self.hass), self.entry.entry_id
        ):
            if gone(entry.unique_id):
                self.entities.pop(entry.unique_id, None)
                er.async_get(self.hass).async_remove(entry.entity_id)
        for ref in payload.entities:
            async_clear_foreign_state(self.hass, ref.entity_id)
        self._async_notify()
        for wanted, async_add_entities in self._platforms:
            new = {
                known_as: make()
                for known_as, make in wanted(payload).items()
                if known_as not in self.entities and not gone(known_as)
            }
            for entity in new.values():
                async_prepare(self.hass, entity)
            self.entities |= new
            async_add_entities(new.values())
        entities = list(self.entities.values())
        hand_over = await async_hand_over(self.hass, entities)
        for entity in entities:
            if entity.refused:
                self.async_forget(entity)
        self._async_tell()
        if self._known != before:
            await self._store.async_save(asdict(self._known))
        return hand_over

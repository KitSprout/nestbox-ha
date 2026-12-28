"""The view that receives the app's data.

The status of the answer tells the app what to do: at 200 the integration has the
entities, at 404 there is none and the app writes them itself, and at any other it
writes nothing.
"""

from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.loader import async_get_loaded_integration

from .const import CONF_SLUG, DOMAIN, PROTOCOL
from .issues import async_set_other_app
from .models import Payload, PayloadError, ProtocolError, is_older, parse_payload
from .takeover import async_clear_foreign_state, async_clear_left_states

if TYPE_CHECKING:
    from .hub import NestboxConfigEntry


class RefusedError(Exception):
    """An answer that says why the data are not taken."""

    def __init__(self, status: HTTPStatus, message: str) -> None:
        """Note the answer."""
        super().__init__(message)
        self.status = status


class NestboxStateView(HomeAssistantView):
    """Receives what every app of this Home Assistant sends."""

    url = "/api/nestbox/state"
    name = "api:nestbox:state"

    async def post(self, request: web.Request) -> web.Response:
        """Give the data to the app's entry."""
        if not request[KEY_HASS_USER].is_admin:
            raise Unauthorized
        hass = request.app[KEY_HASS]
        try:
            raw = await request.json()
        except ValueError:
            raw = None
        try:
            entry, payload = _accept(hass, raw)
        except RefusedError as err:
            return self.json_message(str(err), err.status)
        hand_over = await entry.runtime_data.async_receive(payload)
        if not hand_over.complete:
            return self.json(
                {"refused": hand_over.refused, "late": hand_over.late},
                HTTPStatus.SERVICE_UNAVAILABLE,
            )
        version = async_get_loaded_integration(hass, DOMAIN).version
        return self.json(
            {
                "version": str(version),
                "protocol": PROTOCOL,
                "too_old": is_older(version, payload.min_integration),
                # What the app is asked: only here, as nobody but this answers its data.
                "requests": entry.runtime_data.asked,
            }
        )


@callback
def _accept(hass: HomeAssistant, raw: Any) -> tuple[NestboxConfigEntry, Payload]:
    """Return the data and the entry they are for.

    Whether there is an entry at all comes before the data are read: without one the app
    has to write its entities itself, whatever is wrong with the data.
    """
    if not isinstance(raw, dict):
        raise RefusedError(HTTPStatus.BAD_REQUEST, "A JSON object is needed")
    entries: list[NestboxConfigEntry] = hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    if not entries:
        raise RefusedError(HTTPStatus.NOT_FOUND, "No entry is enabled")
    async_clear_left_states(hass)
    try:
        payload = parse_payload(raw)
    except ProtocolError as err:
        _note_protocol(entries, err)
        raise RefusedError(HTTPStatus.UPGRADE_REQUIRED, str(err)) from err
    except PayloadError as err:
        raise RefusedError(HTTPStatus.BAD_REQUEST, str(err)) from err
    for entry in entries:
        if entry.data[CONF_SLUG] == payload.app.slug:
            async_set_other_app(hass, payload.app.slug, there=False)
            if entry.state is not ConfigEntryState.LOADED:
                raise RefusedError(
                    HTTPStatus.SERVICE_UNAVAILABLE, "The entry is not loaded"
                )
            return entry, payload
    # The app writes no states any more; its last ones would stay for ever.
    for ref in payload.entities:
        async_clear_foreign_state(hass, ref.entity_id)
    async_set_other_app(hass, payload.app.slug, there=not payload.stopping)
    raise RefusedError(HTTPStatus.CONFLICT, "Another Nestbox app has the entry")


@callback
def _note_protocol(entries: list[NestboxConfigEntry], err: ProtocolError) -> None:
    """Tell the entry of the app that its data came in another form."""
    for entry in entries:
        if entry.data[CONF_SLUG] == err.slug and entry.state is ConfigEntryState.LOADED:
            entry.runtime_data.issues.async_note_protocol(err.protocol)

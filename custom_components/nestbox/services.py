"""The actions: what automations and scripts can ask of Nestbox."""

from collections.abc import Callable, Coroutine
from dataclasses import asdict, dataclass
from typing import Any

from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, service
from homeassistant.loader import async_get_integration
from homeassistant.util.hass_dict import HassKey
from homeassistant.util.yaml import load_yaml_dict
import probatio

from .const import DOMAIN
from .differ import BUSY, IDLE
from .hub import NestboxHub
from .models import Payload, time_text
from .runs import RunRequest, async_run

ATTR_ACTIVITY = "activity"
ATTR_FOLDER = "folder"
ATTR_MODEL = "model"
ATTR_PROMPT = "prompt"
ATTR_TIMEOUT = "timeout"

RUN = "run"
GET_SESSIONS = "get_sessions"
GET_EVENTS = "get_events"


@dataclass
class FolderMenu:
    """The folders the actions offer, and the fields of the actions without them."""

    fields: dict[str, dict[str, Any]]
    folders: list[str]


DATA_MENU: HassKey[FolderMenu] = HassKey(f"{DOMAIN}_folder_menu")


async def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions, which are there while no app is, so automations load."""
    integration = await async_get_integration(hass, DOMAIN)
    described = await hass.async_add_executor_job(
        load_yaml_dict, str(integration.file_path / "services.yaml")
    )
    hass.data[DATA_MENU] = FolderMenu(
        {action: described[action]["fields"] for action in (RUN, GET_SESSIONS)}, []
    )
    for action in ACTIONS:
        _async_register(hass, action)


@callback
def async_offer_folders(hass: HomeAssistant) -> None:
    """Offer the folders of all apps where an action asks for one, once they change."""
    menu = hass.data[DATA_MENU]
    folders = sorted(
        {
            folder
            for entry in hass.config_entries.async_loaded_entries(DOMAIN)
            for folder in entry.runtime_data.folders or ()
        }
    )
    if not folders or folders == menu.folders:
        return
    menu.folders = folders
    selector = {"select": {"options": folders, "custom_value": True}}
    for action, fields in menu.fields.items():
        folder = fields[ATTR_FOLDER] | {"selector": selector}
        service.async_set_service_schema(
            hass, DOMAIN, action, {"fields": fields | {ATTR_FOLDER: folder}}
        )
        # Browsers that are open ask for the actions again only when one is registered.
        _async_register(hass, action)


@callback
def _get_hub(call: ServiceCall) -> NestboxHub:
    """Return the app the call is for, which has to be named if there are several."""
    entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)
    entries = call.hass.config_entries.async_entries(
        DOMAIN, include_ignore=False, include_disabled=False
    )
    if entry_id is None and len(entries) > 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="several_apps"
        )
    entry = service.async_get_config_entry(call.hass, DOMAIN, entry_id)
    hub: NestboxHub = entry.runtime_data
    return hub


@callback
def _check_folder(hub: NestboxHub, folder: str) -> None:
    """Raise if Nestbox lists its folders and this is none of them."""
    if hub.folders is not None and folder not in hub.folders:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_folder",
            translation_placeholders={
                "folder": folder,
                "folders": ", ".join(hub.folders),
            },
        )


@callback
def _get_data(hub: NestboxHub) -> Payload:
    """Return the app's data if they are current."""
    if hub.data is None or not hub.available:
        raise hub.error("no_data")
    if not hub.data.installed:
        raise hub.error("not_set_up")
    return hub.data


async def _async_run(call: ServiceCall) -> ServiceResponse:
    """Have Claude Code answer a prompt in a folder, and return its answer."""
    hub = _get_hub(call)
    if not call.data[ATTR_PROMPT].strip():
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="no_prompt"
        )
    _check_folder(hub, call.data[ATTR_FOLDER])
    request = RunRequest(
        call.data[ATTR_FOLDER],
        call.data[ATTR_PROMPT],
        call.data[ATTR_TIMEOUT],
        call.data.get(ATTR_MODEL),
    )
    return asdict(await async_run(hub, request, call.context))


async def _async_get_sessions(call: ServiceCall) -> ServiceResponse:
    """Return the active sessions, or those of a folder or an activity."""
    hub = _get_hub(call)
    sessions = _get_data(hub).sessions
    if sessions is None:
        raise hub.error("not_read")
    folder = call.data.get(ATTR_FOLDER)
    if folder is not None:
        _check_folder(hub, folder)
    activities = call.data.get(ATTR_ACTIVITY)
    return {
        "sessions": [
            session.as_row()
            for session in sessions
            if folder in (None, session.folder)
            and (activities is None or session.activity in activities)
        ]
    }


async def _async_get_events(call: ServiceCall) -> ServiceResponse:
    """Return the open events that need the user."""
    hub = _get_hub(call)
    status = _get_data(hub).status
    if status is None or status.events is None:
        raise hub.error("not_read")
    return {
        "events": [
            {
                "id": event.id,
                "code": event.code,
                "folder": event.folder,
                "what": event.what,
                "todo": event.todo,
                "started_at": time_text(event.started_at),
            }
            for event in status.events
            if event.needs_user
        ]
    }


@dataclass(frozen=True)
class Action:
    """How an action is registered."""

    handler: Callable[[ServiceCall], Coroutine[Any, Any, ServiceResponse]]
    fields: dict[probatio.Marker, Any]
    response: SupportsResponse = SupportsResponse.ONLY
    only_admins: bool = False


ACTIONS = {
    # A user who is no administrator is refused; an automation is nobody's call.
    RUN: Action(
        _async_run,
        {
            probatio.Required(ATTR_FOLDER): cv.string,
            probatio.Required(ATTR_PROMPT): cv.string,
            probatio.Optional(ATTR_TIMEOUT, default=900): probatio.All(
                probatio.Coerce(int), probatio.Range(min=1, max=3600)
            ),
            probatio.Optional(ATTR_MODEL): cv.string,
        },
        SupportsResponse.OPTIONAL,
        only_admins=True,
    ),
    GET_SESSIONS: Action(
        _async_get_sessions,
        {
            probatio.Optional(ATTR_FOLDER): cv.string,
            probatio.Optional(ATTR_ACTIVITY): probatio.All(
                cv.ensure_list, [probatio.In((*BUSY, IDLE))]
            ),
        },
    ),
    GET_EVENTS: Action(_async_get_events, {}),
}


@callback
def _async_register(hass: HomeAssistant, name: str) -> None:
    """Register an action, in the place of what is registered already."""
    action = ACTIONS[name]
    schema = probatio.Schema(
        {probatio.Optional(ATTR_CONFIG_ENTRY_ID): cv.string, **action.fields}
    )
    if action.only_admins:
        service.async_register_admin_service(
            hass, DOMAIN, name, action.handler, schema, action.response
        )
    else:
        hass.services.async_register(
            DOMAIN, name, action.handler, schema, action.response
        )

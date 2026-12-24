"""The Nestbox app, as the Supervisor knows it.

The only module that uses the Supervisor's integration, and only inside its
functions: where there is no Supervisor, the library it needs may be missing.
"""

from dataclasses import dataclass

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.hassio import is_hassio

REPOSITORY = "https://github.com/KitSprout/nestbox-ha"
# The slug of the app from the repository above. The same repository written in another
# way gives another first part, so apps are found by the end of their slug.
STORE_SLUG = "44225ccf_nestbox"

SLUG_ENDING = "_nestbox"
DEVELOPMENT_SLUG = "local_nestbox_dev"

STATE_STARTED = "started"


class NoSupervisorError(HomeAssistantError):
    """Home Assistant cannot run apps here."""


class SupervisorSilentError(HomeAssistantError):
    """The Supervisor gave no answer."""


@dataclass(frozen=True)
class FoundApp:
    """An installed Nestbox app."""

    slug: str
    name: str
    state: str


async def find_apps(hass: HomeAssistant) -> list[FoundApp]:
    """Return the installed Nestbox apps, whatever repository they come from."""
    if not is_hassio(hass):
        raise NoSupervisorError

    from aiohasupervisor import SupervisorError  # noqa: PLC0415
    from homeassistant.components.hassio import (  # noqa: PLC0415
        get_supervisor_client,
    )

    try:
        apps = await get_supervisor_client(hass).addons.list()
    except SupervisorError as err:
        raise SupervisorSilentError from err
    return [
        FoundApp(app.slug, app.name, str(app.state))
        for app in apps
        if app.slug.endswith(SLUG_ENDING) or app.slug == DEVELOPMENT_SLUG
    ]

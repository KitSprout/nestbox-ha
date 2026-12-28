"""The name of a further account's app in Home Assistant's sidebar."""

from typing import TYPE_CHECKING

from homeassistant.components.frontend import (
    DATA_PANELS,
    async_register_built_in_panel,
)
from homeassistant.const import EVENT_PANELS_UPDATED
from homeassistant.core import Event, HomeAssistant, callback

from .app import account_of, account_title
from .const import CONF_SIDEBAR_ACCOUNT, CONF_SLUG

if TYPE_CHECKING:
    from .hub import NestboxConfigEntry


@callback
def async_name_panel(hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
    """Show the account in the sidebar while its entry is loaded, if the user wants it.

    The app's own title is the first app's. Home Assistant registers the panel with it at
    its start, and when the user turns "Show in sidebar" on, so each time is looked at. A
    title the user has given the panel in Home Assistant itself stays before this one.
    """
    slug: str = entry.data[CONF_SLUG]
    account = account_of(slug)
    if not account or not entry.options.get(CONF_SIDEBAR_ACCOUNT, False):
        return
    wanted = account_title(account)
    own: str | None = None

    @callback
    def give(title: str | None) -> None:
        """Register the panel as it is, but for its title."""
        panel = hass.data.get(DATA_PANELS, {}).get(slug)
        if panel is None or panel.sidebar_title == title:
            return
        async_register_built_in_panel(
            hass,
            panel.component_name,
            title,
            panel.sidebar_icon,
            panel.sidebar_default_visible,
            slug,
            panel.config,
            panel.require_admin,
            update=True,
            config_panel_domain=panel.config_panel_domain,
            show_in_sidebar=panel.show_in_sidebar,
        )

    @callback
    def look(_event: Event | None = None) -> None:
        """Give the panel its name, and keep the app's own for later."""
        nonlocal own
        panel = hass.data.get(DATA_PANELS, {}).get(slug)
        if panel is not None and panel.sidebar_title != wanted:
            own = panel.sidebar_title
            give(wanted)

    stop = hass.bus.async_listen(EVENT_PANELS_UPDATED, look)

    @callback
    def end() -> None:
        """Give the panel the app's own title back."""
        stop()
        if own is not None:
            give(own)

    entry.async_on_unload(end)
    look()

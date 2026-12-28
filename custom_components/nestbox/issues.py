"""What the user has to do for an app: Home Assistant's repairs.

Each repair is opened and closed by what is known of the app. What the app sends tells
most of it; while it sends nothing, the Supervisor is asked what became of it.
"""

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.loader import async_get_loaded_integration

from .app import (
    STATE_ERROR,
    STATE_STARTED,
    account_of,
    async_get_work,
    find_apps,
    has_boot_issue,
    is_first,
)
from .const import APP_LIMIT, CONF_SLUG, DOMAIN, LOOK_EVERY, MIN_APP, PROTOCOL
from .models import Payload, Status, is_older

if TYPE_CHECKING:
    from .hub import NestboxConfigEntry

SETUP_UNFINISHED = "setup_unfinished"
NO_FOLDER = "no_folder"
LOGIN_INVALID = "login_invalid"
LOGIN_REFUSED = "login_refused"
PROTOCOL_DIFFERS = "protocol"
APP_STOPPED = "app_stopped"
APP_MISSING = "app_missing"
APP_OUTDATED = "app_outdated"
OTHER_APP = "other_app"
APP_TOO_OLD = "app_too_old"
INTEGRATION_TOO_OLD = "integration_too_old"
RESTART_NEEDED = "restart_needed"

# What the app's data tell, and what the Supervisor tells while there are none.
BY_DATA = (
    SETUP_UNFINISHED,
    NO_FOLDER,
    LOGIN_INVALID,
    LOGIN_REFUSED,
    PROTOCOL_DIFFERS,
    INTEGRATION_TOO_OLD,
    RESTART_NEEDED,
)
BY_SUPERVISOR = (APP_STOPPED, APP_MISSING, APP_OUTDATED)

# The repairs that make something work again, rather than tell what is left to do.
ERRORS = (LOGIN_INVALID, LOGIN_REFUSED, PROTOCOL_DIFFERS, APP_STOPPED, APP_MISSING)
FIXABLE = (APP_STOPPED, APP_MISSING, APP_TOO_OLD, RESTART_NEEDED)

# The short name of Nestbox's own folder, which is always there.
ENTRY_FOLDER = "entry"

NOT_INSTALLED = "not installed"


class NestboxIssues:
    """The repairs of one entry's app."""

    def __init__(self, hass: HomeAssistant, entry: NestboxConfigEntry) -> None:
        """Start without a repair."""
        self.hass = hass
        self.entry = entry
        self.slug: str = entry.data[CONF_SLUG]
        # Whether the app sent something since the last look, and the state the
        # Supervisor has given for it since then, with the seconds it has lasted.
        self._heard = False
        self._state: str | None = None
        self._lasted = 0

    @callback
    def async_open(self) -> None:
        """Look after the app from now on."""
        self.entry.async_on_unload(
            async_track_time_interval(
                self.hass, self._async_look, timedelta(seconds=LOOK_EVERY)
            )
        )

    @callback
    def async_close(self) -> None:
        """Close every repair: nobody looks after the app any more.

        One the user ignores is not shown, and stays so when the entry is loaded again.
        """
        for issue in list(ir.async_get(self.hass).issues.values()):
            # Another app's repair has no entry.
            if (
                issue.domain == DOMAIN
                and issue.config_entry_id in (self.entry.entry_id, None)
                and issue.dismissed_version is None
            ):
                ir.async_delete_issue(self.hass, DOMAIN, issue.issue_id)

    @callback
    def async_take(self, payload: Payload) -> None:
        """Judge by the app's data; what they do not tell stays as it is."""
        self._async_note_sign()
        self._async_set(PROTOCOL_DIFFERS, False)
        self._async_judge_versions(payload)
        self._async_set(SETUP_UNFINISHED, not payload.installed)
        if not payload.installed:
            self._async_set(NO_FOLDER, False)
            self._async_set(LOGIN_INVALID, False)
            self._async_set(LOGIN_REFUSED, False)
            return
        if (status := payload.status) is None:
            return
        if status.folders:
            others = any(folder.short != ENTRY_FOLDER for folder in status.folders)
            self._async_set(NO_FOLDER, not others)
        if status.login in ("valid", "invalid"):
            self._async_set(LOGIN_INVALID, status.login == "invalid")
        self._async_judge_refusal(status)

    @callback
    def _async_first_tells(self) -> bool:
        """Return whether the first app's repairs tell of the versions for this app too.

        There is one integration for all apps, and an account's app follows the first
        one's version: one repair is enough, not one for each account.
        """
        return account_of(self.slug) != "" and any(
            is_first(entry.data[CONF_SLUG])
            for entry in self.hass.config_entries.async_loaded_entries(DOMAIN)
        )

    @callback
    def _async_judge_versions(self, payload: Payload) -> None:
        """Judge whether each side is new enough for the other; both go on working."""
        self._async_set_app_age(payload.app.version)
        version = async_get_loaded_integration(self.hass, DOMAIN).version
        # The app has updated the files; what runs here is what they were at the start.
        updated = is_older(version, payload.placed_integration)
        told = self._async_first_tells()
        self._async_set(
            RESTART_NEEDED,
            updated and not told,
            version=str(version),
            placed=payload.placed_integration or "",
        )
        self._async_set(
            INTEGRATION_TOO_OLD,
            is_older(version, payload.min_integration) and not updated and not told,
            version=str(version),
            needed=payload.min_integration or "",
        )

    @callback
    def _async_set_app_age(self, version: str) -> bool:
        """Open or close the repair of an app that is too old; return whether it is."""
        old = is_older(version, MIN_APP)
        there = old and not self._async_first_tells()
        self._async_set(APP_TOO_OLD, there, version=version, needed=MIN_APP)
        return old

    @callback
    def _async_judge_refusal(self, status: Status) -> None:
        """Judge whether Claude refuses Remote Control to a sign-in that is valid.

        Nestbox's own folder tells, with an event that needs the user; without one it is
        only the trace of a sign-in that was renewed. Nestbox tries to start the folder
        every few minutes and gives no reason then, so a refusal lasts until it is online.
        """
        entry = next(
            (folder for folder in status.folders or () if folder.short == ENTRY_FOLDER),
            None,
        )
        if status.login == "invalid" or (entry and entry.state == "online"):
            self._async_set(LOGIN_REFUSED, False)
        elif (
            status.login == "valid"
            and entry
            and entry.reason == "login_invalid"
            and any(
                (event.code, event.folder) == ("folder_needs_action", ENTRY_FOLDER)
                for event in status.events or ()
            )
        ):
            self._async_set(LOGIN_REFUSED, True)

    @callback
    def async_note_protocol(self, protocol: int) -> None:
        """Say which side is older: the app's data came in another form."""
        self._async_note_sign()
        side = "app" if protocol < PROTOCOL else "integration"
        there = not self._async_first_tells()
        self._async_set(PROTOCOL_DIFFERS, there, f"{PROTOCOL_DIFFERS}_{side}")

    @callback
    def _async_note_sign(self) -> None:
        """Note that the app runs and sends."""
        self._heard = True
        self._state = None
        for key in BY_SUPERVISOR:
            self._async_set(key, False)

    @callback
    def _async_look(self, _now: datetime) -> None:
        """Ask for the app's state if it sent nothing since the last look."""
        if self._heard:
            self._heard = False
            return
        self.entry.async_create_background_task(
            self.hass, self._async_judge_app(), f"{DOMAIN}: look after {self.slug}"
        )

    async def _async_judge_app(self) -> None:
        """Judge by what the Supervisor says of an app that sends nothing."""
        if async_get_work(self.hass, self.slug):
            return
        try:
            apps = await find_apps(self.hass)
            app = next((app for app in apps if app.slug == self.slug), None)
            state = app.state if app else NOT_INSTALLED
            self._lasted = self._lasted + LOOK_EVERY if state == self._state else 0
            self._state = state
            lasts = self._lasted >= APP_LIMIT
            # A user's own stop is no error, and the Supervisor's own repair is enough.
            failed = (
                state == STATE_ERROR
                and lasts
                and not await has_boot_issue(self.hass, self.slug)
            )
        except HomeAssistantError:
            return
        if self._heard:
            return
        if state == NOT_INSTALLED:
            for key in BY_DATA:
                self._async_set(key, False)
        self._async_set(APP_MISSING, state == NOT_INSTALLED)
        self._async_set(APP_STOPPED, failed)
        # An app that is too old sends nothing for that reason: one repair is enough.
        old = self._async_set_app_age(app.version if app else "")
        self._async_set(APP_OUTDATED, state == STATE_STARTED and lasts and not old)

    @callback
    def _async_set(
        self, key: str, there: bool, text: str | None = None, **names: str
    ) -> None:
        """Open a repair, or close it."""
        issue_id = f"{key}_{self.entry.entry_id}"
        if not there:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            config_entry_id=self.entry.entry_id,
            data={"entry_id": self.entry.entry_id, "repair": key},
            is_fixable=key in FIXABLE,
            severity=ir.IssueSeverity.ERROR
            if key in ERRORS
            else ir.IssueSeverity.WARNING,
            translation_key=text or key,
            translation_placeholders={
                "app": self.entry.title,
                "slug": self.slug,
                "panel": f"/app/{self.slug}",
                "page": f"/config/app/{self.slug}/info",
                **names,
            },
        )


@callback
def async_set_other_app(hass: HomeAssistant, slug: str, *, there: bool) -> None:
    """Open or close the repair of an app that sends data and has no entry."""
    issue_id = f"{OTHER_APP}_{slug}"
    # An entry that is disabled or ignored counts too: that is the user's choice.
    entry = hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, slug)
    if there and entry is None:
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            data={"repair": OTHER_APP},
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=OTHER_APP,
            translation_placeholders={"slug": slug},
        )
        return
    # An app that only stopped comes back: what the user ignores is to stay ignored.
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    if issue is not None and (entry is not None or issue.dismissed_version is None):
        ir.async_delete_issue(hass, DOMAIN, issue_id)

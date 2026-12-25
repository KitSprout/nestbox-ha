"""A run: the app has Claude Code answer a prompt in one of Nestbox's folders."""

from dataclasses import asdict, dataclass

from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError

from .app import STATE_STARTED, find_apps
from .const import EVENT_RUN, EVENT_RUN_DONE
from .hub import NestboxHub

# Seconds the app may need for its answer once the run's own time has ended.
ANSWER_LIMIT = 60
NO_ANSWER = "no_answer"


@dataclass(frozen=True)
class RunRequest:
    """What Claude Code is asked, and within how many seconds."""

    folder: str
    prompt: str
    timeout: int
    model: str | None


@dataclass(frozen=True)
class RunAnswer:
    """What became of a run; `status` is the app's word, or `no_answer`."""

    status: str
    result: str = ""
    exit_code: int | None = None
    duration_s: int | None = None
    truncated: bool = False


async def async_run(
    hub: NestboxHub, request: RunRequest, context: Context
) -> RunAnswer:
    """Have the app run the prompt; raise where it is known that it cannot."""
    await _check(hub)
    data = {name: value for name, value in asdict(request).items() if value}
    answer = await hub.async_request(
        EVENT_RUN, EVENT_RUN_DONE, data, request.timeout + ANSWER_LIMIT, context
    )
    if answer is None:
        return RunAnswer(NO_ANSWER)
    return RunAnswer(
        answer.get("status", ""),
        # Claude Code ends its output with a line break, which is no part of the answer.
        (answer.get("result") or "").rstrip("\n"),
        answer.get("exit_code"),
        answer.get("duration_s"),
        answer.get("truncated") is True,
    )


async def _check(hub: NestboxHub) -> None:
    """Raise what keeps the app from any run."""
    if (data := hub.data) is None:
        # Before its first data, or an app too old to send any.
        try:
            apps = await find_apps(hub.hass)
        except HomeAssistantError:
            return
        if not any((app.slug, app.state) == (hub.slug, STATE_STARTED) for app in apps):
            raise hub.error("app_not_running")
        return
    if not hub.available:
        raise hub.error("no_data")
    if not data.installed:
        raise hub.error("not_set_up")
    if not data.runs.enabled:
        raise hub.error("runs_off")
    if data.status and data.status.login == "invalid":
        raise hub.error("login_invalid")

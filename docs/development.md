# Development

How the app and the Home Assistant integration are laid out, tried, checked and released, and how the app moves to a new
Nestbox release. For using them, see the [README](../README.md) and the app's [Documentation](../nestbox/DOCS.md).

## Layout

| Path | What it holds |
| --- | --- |
| `repository.yaml` | The repository's name for Home Assistant's app store |
| `nestbox/config.yaml` | The app: version, panel, options, mapped folders |
| `nestbox/Dockerfile` | Fetches the Nestbox release binary, checks its signature and SHA-256, fetches the pinned Home Assistant CLI (`ha`) and checks its SHA-256, adds the panel's programs |
| `nestbox/rootfs/etc/s6-overlay/s6-rc.d/` | The services: `init-nestbox` (first-setup seed), `init-startup` (the options `apk_packages` and `init_commands`), `nestbox` (the keeper, Nestbox's s6 service), `nestbox-update` (moves an install to the image's Nestbox), `terminal` (ttyd and tmux), `ingress` (nginx, accepting only the Supervisor), `ha-bridge` (Nestbox in Home Assistant: entities and runs; its `finish` marks the entities unavailable, or tells the integration that has them that the app stops) |
| `nestbox/rootfs/opt/nestbox/` | The app's programs: `window.sh` (setup, sign-in, options, then Claude Code), `bin/claude` (runs the Claude Code Nestbox verified, with the `extra_folders` as `--add-dir`), `tmux-session.sh` (ttyd's program, the panel's tmux session), `panel-summary.sh` and `panel-summary.jq` (the line at the top of the panel), `panel-show.bash` and `panel-overview.jq` (the overview, a menu of tmux, or on a page too low for it a window of tmux that looks the same), `panel-folders.bash` (the menus of Nestbox's folders), `panel-do.bash` (a window that adds, restarts, disables, enables or removes one, or installs the integration), `panel-shell.sh` (the button `$`), `panel-dashboard.sh` (the button **Dashboard**), `web/` (the page's script `panel.js` and font, and for the dashboard's page the script `dashboard-links.js` and `dashboard-off.html`, shown while it does not run), `seed.sh` (before the first setup), `startup.sh` (packages and commands at each start), `update-lib.sh` (what `update.sh` and `window.sh` share: waiting for the folders, and the restart of those left on the old settings), `update.sh` (runs the new Nestbox's install after an app update; one that fails leaves a mark, and the next panel window or start finishes it), `env.sh` (shared environment, and `nb_ask`, by which the panel and `ha-bridge.sh` ask Nestbox), `ha-bridge.sh` (the data for an integration, the entities while none has them, and the WebSocket that receives requests), `ha-run.sh` (one run: queue, `nestbox claude -p`, answer), `ha-action.sh` (one request to restart a folder, update or back up, which Nestbox has to allow), `ha-lib.sh` (shared by them), `ha-link.sh` (gives an integration the data, decides from its answer who writes the entities, offers its setup, and reads from Nestbox's settings which actions it allows), `copies.sh` (makes and renews the files of the apps of further accounts, and lists the accounts for the panel), `ha-integration.sh` (puts the integration that the image brings into Home Assistant's configuration when the user asks in the panel, and renews that copy at the app's start), `integration/` (that integration: a copy, made by `tools/copy-integration.sh`), `ha-entities.jq` (Nestbox's answers to entity states), `ha-payload.jq` (the same answers to the data for an integration in Home Assistant) |
| `nestbox/rootfs/etc/` | `nestbox/tmux.conf` (the panel's tmux: its keys, buttons and menu), `profile.d/nestbox.sh` (the app's folders on `PATH` in the panel's login shell), `nginx/nestbox.conf` (the ingress front, which puts the panel's font and script into ttyd's page, and passes on the page of the extension `dashboard` from port 8420), `claude-code/managed-settings.json` (what Claude Code may not read) |
| `nestbox/DOCS.md`, `nestbox/README.md`, `nestbox/CHANGELOG.md`, `nestbox/translations/` | What Home Assistant shows: the Documentation tab, the store text, the changes before an update, the option names |
| `custom_components/nestbox/` | The Home Assistant integration: `config_flow.py` (its setup, which takes an installed app, asks before it starts one, and without one shows how to install it, and its options), `app.py` (the Nestbox app as the Supervisor knows it, and the work of starting it, which goes on when the setup's page is closed), `accounts.py` (the apps of further accounts: their install, their updates after the first app, and the question when that one is gone), `sidebar.py` (the option to show an account in the sidebar), `http.py` (receives the app's data and answers what the app is to do), `models.py` (reads the data), `hub.py` (one app, its data and its entities), `differ.py` (what happened between two of its data), `takeover.py` (gives the entities the ids the app wrote them under, and clears states the app left), `entity.py`, `sensor.py`, `event.py` and `button.py` (the entities; the buttons only while the app says that Nestbox allows what they do), `services.py` and `services.yaml` (the actions `nestbox.run`, `nestbox.get_sessions` and `nestbox.get_events`, and the menu of folders in them), `runs.py` (one run by `nestbox.run`: what keeps the app from it, the request and its answer), `issues.py` (when a repair opens and closes: by the app's data, and by what the Supervisor says of an app that sends none), `repairs.py` (the fixes of those that have one), `diagnostics.py` (what a user can add to a report, without titles, addresses and names), `icons.json`, `translations/` (every text a user reads), `quality_scale.yaml` (Home Assistant's rules for an integration, and which are met), `brand/` (its icon, from Nestbox's `brand/svg/nestbox-mark.svg`) |
| `blueprints/automation/nestbox/` | Automations that Home Assistant can import by their address: a notification for an event that needs the user, for a session that waits or has finished, and for a usage limit that passes a threshold. They use the integration's entities |
| `hacs.json` | The integration for HACS: its name and the oldest Home Assistant release it runs on |
| `tests/`, `pyproject.toml`, `requirements_test.txt` | The tests of the integration and the blueprints, the settings of pytest, ruff and mypy, and the packages they need (see [Checks](#checks)) |
| `site/` | The demo at <https://kitsprout.github.io/nestbox-ha/>: `index.html` and `assets/demo.js` with the English texts, `zh-TW.json` with the Chinese for each, `build.py`, which puts them together with the app's version (see [The demo](#the-demo)) |
| `tools/check-public.sh` | Guards the public text, as in Nestbox |
| `tools/test-site.py` | Clicks through the demo in a browser (see [The demo](#the-demo)) |
| `tools/test-ha-entities.sh`, `tools/ha-entities/` | Checks `ha-entities.jq` against fixed answers (see [Checks](#checks)) |
| `tools/test-ha-payload.sh`, `tools/ha-payload/` | Checks `ha-payload.jq` against fixed answers (see [Checks](#checks)) |
| `tools/test-ha-link.sh` | Checks who writes the entities, by Home Assistant's answer, and which actions Nestbox allows (see [Checks](#checks)) |
| `tools/copy-integration.sh` | Makes the app's copy of the integration, or checks that it is the same (see [Versions](#versions)) |
| `tools/test-ha-integration.sh` | Checks how the app installs and renews that copy (see [Checks](#checks)) |
| `tools/test-panel.sh` | Checks the panel's sign-in and the end of an update (see [Checks](#checks)) |
| `tools/test-copies.sh` | Checks how the first app makes and renews the apps of further accounts (see [Checks](#checks)) |
| `tools/check-local.sh` | Runs every check that needs no Docker (see [Checks](#checks)) |
| `tools/test-ha-bridge.sh`, `tools/fake-ha.py` | Runs the app's link to Home Assistant against a stand-in for Home Assistant (see [Checks](#checks)) |
| `tools/smoke-test.sh` | Builds and runs the app's image for one architecture (see [Checks](#checks)) |
| `tools/test-ha-supervisor.sh` | Runs the app and the integration in a complete Home Assistant (see [Checks](#checks)) |

## Trying a change

Copy the `nestbox/` folder into the host's local apps folder and install it from the app store's Local apps, as Home
Assistant's [Your first app](https://contributors.home-assistant.io/apps/first-app/) describes. Give the copy its own
`name` in its `config.yaml` to keep it apart from an installed Nestbox app, and raise the version (a fourth
number) for the Supervisor to offer it an update. The integration finds an installed app by its slug, which has to end
in `_nestbox`, so for a trial with it the copy keeps the slug `nestbox`; the Supervisor makes it `local_nestbox`.

Two first Nestbox apps on one Home Assistant (two installs, such as this copy beside the published app) write the same
entity ids while no integration has them; the apps of further accounts do not, as their ids carry the account
(`sensor.nestbox_user_*`). For the integration,
copy `custom_components/nestbox/` into `custom_components/` of Home Assistant's configuration folder and restart Home
Assistant; a changed file needs a restart again.

## Checks

`tools/check-local.sh` runs, in one command before a push, every check of the CI that needs no Docker: the public text,
the shell syntax, the app's tests in `tools/`, the demo's build and, with `PYTHON` set to a Python that has
`requirements_test.txt`, the integration's tests with their coverage, ruff and mypy. It names what it skipped.

`tools/smoke-test.sh <arch>` builds the app's image on a machine of that architecture and runs it as the Supervisor
would, without the Supervisor: the services start, the panel's terminal and tmux configuration work, the dashboard's button and page do with a
stand-in for it, its login shell
finds `claude`, and `nestbox install` downloads, verifies and runs Claude Code for that architecture, stopping at the
sign-in, which needs a terminal. GitHub Actions runs it for amd64 and aarch64 on hosted machines of each architecture.
What it cannot reach is the Supervisor's part (ingress, the sidebar, options from the app's page), the sign-in and
Remote Control; those are the same on both architectures and are tried on a Home Assistant host.

`tools/test-ha-supervisor.sh` starts the published Supervisor and Home Assistant on a GitHub Actions runner and lets the
Supervisor build and start the app on `main`, then update it to this checkout's. It checks that the update changes none
of the app's entities; that requests from automations are answered, without a sign-in by a refusal; that the app installs
the integration it brings, and asks for the restart until Home Assistant has it; that the app offers
the integration's setup while the integration is installed without an entry, and that no entry is made before that is
confirmed, nor again after it was removed; that the integration takes the entities over, has them again after a restart
of Home Assistant and of the app, and marks them when the app stops; that the app writes them itself once the
integration is disabled or removed; that the integration's setup, on a system without the app, only shows how to install
it, goes on once it is installed, and starts it only after the confirmation; that an app installed after the page was
closed offers the setup, without a restart of Home Assistant; and that with two Nestbox apps it asks which one, and the
other gets a repair that sets it up.

For what needs a Nestbox that is set up, a script stands in for the program `nestbox` in the running app, with the
fixed answers in `tools/ha-payload/`, which the checks change. The actions are called through Home Assistant's API:
`nestbox.run` returns the stand-in's answer and refuses a folder that is not listed, and the two queries return what
the stand-in tells. The buttons are there once its settings allow the actions, reach it with the right command, and
are unavailable when the settings no longer do; and an automation made from a blueprint sends one notification. A
folder removed and a sign-in that ends while Home Assistant is stopped are seen afterwards, the folder's entities
gone, the sign-in with its repair and one event for automations; a repair closes when its reason is gone; and an app
that ends with an error has a repair after its time, one that the user stops none. That time is 600 seconds. The copy
of the integration there has 40 in its place, so that the run stays short; the integration's own tests check the real
one. The script takes over the machine's Docker, so it runs on GitHub Actions only, started by hand on a pushed
branch:

    gh workflow run ci.yml --ref <branch> -f job=supervisor

`tools/test-ha-entities.sh` checks the mapping from Nestbox's answers to Home Assistant's entity states against the
fixed answers in `tools/ha-entities/`; after a deliberate change, `--write` rewrites `expected.json` for review.
`tools/test-ha-payload.sh` checks in the same way, with `tools/ha-payload/`, the data the app gives an integration in
Home Assistant, and `tools/test-ha-link.sh` who writes the entities after each of Home Assistant's answers, and which
actions Nestbox allows. The integration's tests compare what it shows for these data with what the app writes.

`tools/test-ha-integration.sh` runs a copy of `ha-integration.sh` in a temporary folder: what is installed, that only a
newer version takes the place of a copy from the app, and that one from elsewhere, a changed one, or one that the user has
removed stays as it is, as does the copy in a Home Assistant that is too old for the new version.

`tools/test-panel.sh` runs copies of `update.sh` and `window.sh` in a temporary folder with a stand-in for `nestbox`:
that the install waits for folders that are starting, but not for good, what the log says of an install that fails,
who finishes the update, and in which order a new panel window signs in, finishes the update and asks about a refusal
of Remote Control; that the update hands on the folders' registration with Claude, and restarts the folders that are left on
the old settings. It also checks what the line at the top of the panel and the
overview say. The keys, buttons and menus of `tmux.conf` need a page: try them on a Home Assistant host, and look there at
how high the menu is, since tmux opens none that is higher than the page.

`tools/test-copies.sh` runs `copies.sh` in a temporary folder: which names it refuses, what an account's app has of its
own, and that only an installed, older and unchanged copy is renewed.

The panel's symbols font, `nestbox/rootfs/opt/nestbox/web/nestbox-symbols.woff2`, is made by `tools/make-symbols-font.py`
from Noto Sans Symbols 2, whose licence is beside it. A symbol that Claude Code begins to use goes into its list.

`tools/test-ha-bridge.sh` builds the image and runs the service `ha-bridge` in it against `tools/fake-ha.py`, a stand-in
for Home Assistant, with fixed answers of Nestbox: once for each answer an integration can give, for none in time, for
the options, and for the app's stop in each case. It checks which states are written, what the integration is given,
when its setup is offered, and which requests are answered and how. It runs on GitHub Actions only (by hand with
`-f job=bridge`): never start it, or `ha-bridge.sh`, in the container of a running app, whose files and Home Assistant
they would use. Runs with a real Claude Code are tried on a Home Assistant host.

The integration is checked with Home Assistant's own test package, which brings a whole Home Assistant and needs
Python 3.14.2 or later, best in a virtual environment:

    python -m pip install -r requirements_test.txt
    python -m pytest --cov
    ruff check .
    ruff format --check .
    mypy custom_components/nestbox

`tests/fixtures/` holds the app's data as the tests send them, and `tests/snapshots/` every sensor and the diagnostics
with them; after a deliberate change, `python -m pytest --snapshot-update` rewrites the snapshots for review.

GitHub Actions runs these, and two checks that exist there only: hassfest, Home Assistant's check of an integration's
files, and the HACS action, which looks at the repository on GitHub. Started by hand on a pushed branch:

    gh workflow run ci.yml --ref <branch> -f job=integration

`requirements_test.txt` names the Home Assistant release the tests run with; `hacs.json` names the oldest one the
integration can be installed on.

No file but `nestbox/config.yaml` may be called `config.yaml`, `config.yml` or `config.json`: the Supervisor takes each
for an app. GitHub Actions checks it with this command, which must print only that file:

    find . -path ./.git -prune -o \( -name config.yaml -o -name config.yml -o -name config.json \) -print

## The demo

`site/` is a page of its own, without anything from outside: it copies how the panel looks and what its buttons do, and
none of the app's code runs in it. A change of the panel that can be seen there is made there too, and one of the top line
or the overview also in the READMEs' pictures, `docs/images/`. The buttons **Show me in the demo** in the installation's
steps begin the demo where the place a step speaks of is marked. The table of the options is made from `nestbox/config.yaml`,
`nestbox/translations/en.yaml` and `site/options.zh-TW.yaml`. `python3 site/build.py --output <new folder>` builds it in
both languages, and fails when a text has no Chinese; open the folder's `index.html`.

GitHub Actions clicks through it on each pull request, with `tools/test-site.py` in Chrome: it follows the marks through
the tour, from the beginning and from each step, goes there from the installation's steps, and
tries the menu, the keys, and the page at the width of a phone. The pictures it takes are kept with the run for a week. By hand, on a pushed branch: `-f job=site`.

The workflow Pages publishes the demo when it, the app's version, the texts of the options or the panel's font change on `main`, so that it
shows the panel that users get.

## Versions

The app and the integration are released apart, and share one row of numbers.

**The app.** The app version, in `nestbox/config.yaml`, is the Nestbox version it ships, `X.Y.Z`; a change of the app
only adds a fourth number, `X.Y.Z.N`. The Supervisor orders `0.2.1` before `0.2.1.1` and `0.2.1.1` before `0.2.2`; a
suffix such as `0.2.1-1` would not count as newer. Each version is gathered on its own branch `feat/<version>` and goes
into `main` by one pull request; a version on `main` is what Home Assistant offers. The app gets no tag and no GitHub
release.

**The integration.** Its version is `version` in `custom_components/nestbox/manifest.json`. It is released only when it
changes, since each update of it needs a restart of Home Assistant, and then takes the version of the app it goes with; so
it can stand behind the app's: integration 0.4.1 with app 0.4.2. A change between two versions of
Nestbox takes the next fourth number that neither has had.

The app brings the integration, for who installs it from the panel, so a change of the integration is always a change of the
app too, and both get the same new number. The Supervisor builds the image from `nestbox/` alone: after each change of
`custom_components/` or `hacs.json` run `tools/copy-integration.sh`, which makes the copy in
`nestbox/rootfs/opt/nestbox/integration/`. The app replaces a copy it has installed only by one with a higher version, so a
change without a new number never reaches it.

The Marketplace offers each GitHub release of this repository as a version of the integration, so releases and tags belong
to the integration only:

1. Raise the version in `manifest.json`, and merge it into `main`.
2. Make a GitHub release on `main`, not a tag alone, with the tag `v<version>` and the title
   `Nestbox integration v<version>`. Its text says what changed for users, and which app version it needs.

**The oldest version of the other side.** `MIN_APP` in `const.py` is the oldest app the integration works with in full,
and `min_integration` in `ha-payload.jq` the oldest integration the app does. Raise one only when something new needs it, `MIN_APP` in both READMEs too.
The integration compares both, since only it can show something in Home Assistant: its setup ends with a text that asks for
an update of the app, and a repair names the side that is too old and the version it needs. Nothing is stopped by it.
There is no newest version: which later ones do is not known at a release, and the form of the data, below, tells it.

**What goes where.** The app runs Nestbox, gives an integration its data, and writes the entities listed in
`ha-entities.jq` itself while no integration takes them. A new entity, event, action or repair goes into the integration
only, so that nothing is made twice. The integration installs, updates or removes an app only after the user's explicit
step in its setup or a repair: the app of a further account ("Add an account", whose files the first app places, as only
it can write `/addons`), its updates after the first app, and its removal once the first app is gone. The first app
itself is installed by the user, in the app store. The app installs the integration only when the user asks for it in the panel, and restarts Home Assistant never; the integration restarts it, or updates an app that is too old, only when the user
selects that in a repair. It marks its
copy with a list of the files and their sums (`.from-the-app`), and renews only a copy that fits its list. The data name the
version of that copy (`placed_integration`); while it is newer than the integration that runs, a repair asks for the
restart. Nothing of the app runs when it is uninstalled, so the integration stays until the user removes it.

The two sides agree on the form of the data by the number `PROTOCOL` in `const.py` and `protocol` in `ha-payload.jq`.
Fields are only added, and never change their meaning; any other change raises both numbers, and a repair in
Home Assistant then tells the user which side to update.

## Moving to a new Nestbox release

Nestbox never updates itself in the app: it runs in its Home Assistant mode (`NESTBOX_SYSTEM_SERVICE=s6`, status
"updates come from the platform"), and `update.nestbox` is set off as well. A release reaches Home Assistant only
through a new app version, made with these steps.

1. Read what changed between the two releases where the app depends on Nestbox:
   - `go/internal/layout/layout.go`: how the app is recognised, the data location (`/data/nestbox`), Claude Code's
     config folder (`/data/claude-config`), the keeper file (`S6KeeperEnv`: `state/s6-keeper.env`), the Claude Code
     executable (`ClaudeExe`: `versions/claude/<version>/claude`, used by `bin/claude`), and `bin/nestbox` as a link
     into `versions/nestbox/<version>/`.
   - `go/internal/sysservice/s6.go` and `service.go`: the longrun `/run/service/nestbox` and the keeper file's
     contents (`NESTBOX_KEEPER_EXE`).
   - `go/internal/setup/`: install's steps; that install still needs no terminal while the sign-in is valid
     (`update.sh` runs the image's `nestbox install </dev/null` after an app update, once `nestbox status --json` of the
     version before has no folder `starting` or `unknown`, the panel runs it for the first
     setup and as the fallback); `restartIfChanged` (the keeper restarts on the new program); `host.go` (the host
     name taken from the hostname at the first setup, which the app gives from Home Assistant through `host_uts`,
     and kept in `host.toml`).
   - `go/internal/decl/decl.go` `MayCall`: setting changes need a person at a real terminal, which is why changed
     options are applied in the panel (`window.sh`), not at start.
   - `go/internal/releases/sign.go`: the signed message, the signature line and `builtinKeys`.
   - The answers in JSON that the app reads (`docs/json.md`), in `window.sh`, `panel-*.jq`, `panel-folders.bash`,
     `ha-entities.jq`, `ha-payload.jq`, `ha-action.sh`, `ha-run.sh` and `bin/claude`. One field is used that Nestbox 0.4.1
     does not promise there: `host.logins[].expires` of `nestbox status`, for the end of the sign-in in the panel and in
     `sensor.nestbox_login_expires`. When a form changes, `ha-payload.jq` gives an integration that is released already the
     form it knows.
   - What `update.sh` uses without a promise: `run/nests/<folder>/settings.next.json` in Nestbox's data, which is there while a
     folder waits for a restart with new settings, that `nestbox restart` needs a terminal, and Claude Code's files
     `bridge-pointer.json` and `bridge-pointer.host.json` in `projects/`, which note the computer a folder is registered as
     with and without a session of its own. The second is only needed for an update from before 0.4.0. When a Nestbox
     restarts such folders itself, `restart_left_behind` goes.
   - `docs/commands.md`: whether Nestbox runs its verified Claude Code itself; then `bin/claude`
     gives way to it.
   - `docs/limits.md`: the rows for `ha-addon`.
2. In `nestbox/Dockerfile` set `NESTBOX_VERSION`, `NESTBOX_SHA256_AMD64` and `NESTBOX_SHA256_AARCH64` (the
   `nestbox-linux-amd64` and `nestbox-linux-arm64` lines of the release's `SHA256SUMS`) and, only when the release
   changed its keys, `NESTBOX_RELEASE_KEY`. Set the same version in `nestbox/config.yaml` and add it to
   `nestbox/CHANGELOG.md`.
3. Try it on a local copy of the app (see [Trying a change](#trying-a-change)): a clean first setup in the panel
   shows the host online and "updates come from the platform" in `nestbox status`, and the entry online in the
   Claude app. Then update a local copy that runs the previous version and is signed in, with a folder besides the
   entry: its log says `now on Nestbox <version>` without the panel being opened, and in `nestbox status` the login is
   valid and every folder is online.
4. Only then merge the version into `main`. There is no way back for who has updated: Home Assistant offers a higher
   version only, and a lower one on `main` is installed by itself where the app updates automatically. A fault is
   repaired by a new, higher version, which can ship the earlier Nestbox if that runs on the newer one's data; try that
   first. The local copy covers the host's own architecture; the other one is covered by the checks
   (see [Checks](#checks)).

The build checks the signature with `openssl` against `NESTBOX_RELEASE_KEY` and both SHA-256 values, and fails on any
difference; a build that passes with a wrong value is a bug.

## Moving to a new Home Assistant CLI

The `ha` command (option `supervisor_api`) is a pinned release of
[home-assistant/cli](https://github.com/home-assistant/cli). In `nestbox/Dockerfile` set `HA_CLI_VERSION`,
`HA_CLI_SHA256_AMD64` and `HA_CLI_SHA256_AARCH64`, the SHA-256 of the release's `ha_amd64` and `ha_aarch64` (the release
publishes no checksum file: take GitHub's asset digests and check them against the downloaded files), and add the change
to `nestbox/CHANGELOG.md` under a fourth version number. The build fails when a binary's SHA-256 differs.

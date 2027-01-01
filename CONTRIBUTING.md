# Contributing to the Nestbox app and integration

How to propose a change to the Home Assistant app or integration for Nestbox and what a pull request must hold before it
is merged. How the repository is laid out and how both are released is in [docs/development.md](docs/development.md). A
change to Nestbox itself belongs in [KitSprout/nestbox](https://github.com/KitSprout/nestbox).

## Before you start

- **One change per pull request**, on a branch of its own, into the next version's branch `feat/<version>` (for
  example `feat/0.2.1.8`), which goes into `main` by one pull request when the version is complete. The owner reviews
  and merges; what is on `main` is what Home Assistant offers.
- **Open an issue first** for a new option, entity or action, or a change of the panel's behaviour.
- **A bug report** names the versions of the app and the integration, the Home Assistant and Supervisor versions, the
  Claude Code version, what was done, what the app's log or the panel showed, and what was expected, with host names,
  folder names and paths replaced by made-up ones.
- A security problem is not reported in an issue: see [SECURITY.md](SECURITY.md).

## Checks

    tools/check-local.sh                               # every check below that needs no Docker, in one command

or one by one:

    tools/check-public.sh                              # the public-text rules, on every file to be committed
    tools/check-public.sh --commits origin/main..HEAD  # the same on your commit messages
    for f in nestbox/rootfs/opt/nestbox/*.sh nestbox/rootfs/opt/nestbox/bin/* nestbox/rootfs/etc/s6-overlay/s6-rc.d/*/run nestbox/rootfs/etc/s6-overlay/s6-rc.d/*/finish tools/smoke-test.sh tools/copy-integration.sh tools/test-ha-integration.sh tools/test-ha-entities.sh tools/test-ha-payload.sh tools/test-ha-link.sh tools/test-panel.sh tools/test-copies.sh; do sh -n "$f"; done
    for f in nestbox/rootfs/opt/nestbox/*.bash; do bash -n "$f"; done
    node --check nestbox/rootfs/opt/nestbox/web/panel.js
    node --check nestbox/rootfs/opt/nestbox/web/dashboard-links.js
    node --check site/assets/demo.js
    python3 site/build.py --output <new folder>        # the demo; fails when a text lacks its Chinese
    bash -n tools/check-public.sh
    bash -n tools/test-ha-supervisor.sh
    bash -n tools/test-ha-bridge.sh
    tools/test-ha-entities.sh                          # the mapping to Home Assistant entities (needs jq)
    tools/test-ha-payload.sh                           # the data for an integration in Home Assistant (needs jq)
    tools/test-ha-link.sh                              # who writes the entities, by Home Assistant's answer, and which actions Nestbox allows
    tools/copy-integration.sh --check                  # the app's copy of the integration is the same; without --check: makes it anew
    tools/test-ha-integration.sh                       # how the app installs and renews that copy (needs jq)
    tools/test-panel.sh                                # the panel's sign-in, and the end of an update (needs jq)
    tools/test-copies.sh                               # how the first app makes the apps of further accounts (needs jq)

and for the Home Assistant integration, after `python -m pip install -r requirements_test.txt` (Python 3.14.2 or later):

    python -m pytest --cov                             # the tests; coverage stays at 95 % or more, 100 % for config_flow.py
    ruff check .
    ruff format --check .
    mypy custom_components/nestbox

GitHub Actions runs these on every pull request and every push to `main`, a check that no second file is taken for an
app's configuration, `tools/smoke-test.sh` for amd64 and aarch64,
each on a machine of that architecture, `tools/test-ha-bridge.sh`, the app's link to Home Assistant against a stand-in,
and for the integration also Home Assistant's own check (hassfest) and HACS's (see
[Checks](docs/development.md#checks)); started by hand on a branch, they can also run both in a complete Home
Assistant with its Supervisor. A change of the app is also tried on a Home Assistant host (see
[Trying a change](docs/development.md#trying-a-change)); say in the pull request what was tried.

## What a change updates

- **The app's version** in `nestbox/config.yaml`, and its entry in `nestbox/CHANGELOG.md` under Added, Changed, Fixed,
  Removed or Security, when the app changes.
- **The integration's version** in `custom_components/nestbox/manifest.json` when the integration changes, and the oldest
  version of the other side when something new needs it (see [Versions](docs/development.md#versions)); then
  `tools/copy-integration.sh`, as the app brings a copy of it, and the app's version too.
- **`nestbox/DOCS.md`** when the panel, an option, the updates or the folders change; **`nestbox/translations/en.yaml`** and the
  demo's `site/options.zh-TW.yaml` when an option changes.
- **`custom_components/nestbox/translations/en.json`** when a text of the integration changes.
- **`blueprints/automation/nestbox/`** when an entity they use changes: a user's import is a copy, which goes on with
  the entity ids, attributes and event types of the day it was made.
- **`README.md` and `README.zh-TW.md`** when the installation, an option, an entity, event or action of the integration, a repair
  or a limit changes; both together, at the same place, with the same steps, options and paths. If you cannot write
  Chinese, change the English and say so in the pull request.
- **`site/`** when the panel changes what the demo shows, its text in both languages.
- **`docs/development.md`** when the layout, the services or the release steps change.

## Public text

Everything in this repository is public, the commit messages included.

- **English**, but for the Chinese README and the demo's `site/zh-TW.json` and `site/options.zh-TW.yaml`. What the app
  prints, the app's options and the integration are English in Home Assistant.
- **The current state only**, but for the changelog. No roadmap; the READMEs name no version but the oldest ones
  the integration needs.
- **Names.** "Nestbox" is the product, `nestbox` the command; options, keys and paths stay in code format.
- **No internal references, no personal data.** No references to private notes or discussions; no people's names,
  e-mail addresses, host or machine names, home-folder paths or keys, not even in examples.

`tools/check-public.sh` guards these rules, as in Nestbox; an expected hit is listed with its reason in
`tools/check-public.allow`. To also catch your own name or account, put one Perl regular expression per line in
`.git/info/check-public-personal`, which is never committed.

## Commits and pull requests

- A commit's subject is one plain English sentence saying what changes, in the terms of what the app does, without a
  type prefix or a closing full stop. The body, wrapped at about 72 columns, says why when the subject does not.
- The pull request says what changes and why, which checks ran, what was tried on a host, and the changelog entry, as
  its template asks.
- When an AI assistant wrote or shaped the change, the commits say so with a `Co-Authored-By:` trailer naming it. The
  person who opens the pull request has read and run what it contains, and answers for it.

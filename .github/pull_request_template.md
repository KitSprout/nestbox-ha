## What and why

<!-- What changes, and why, in plain words. Link the issue if there is one. -->

## Checks run

- [ ] `tools/check-public.sh` and `tools/check-public.sh --commits origin/main..HEAD` pass
- [ ] The shell scripts pass `sh -n` (see `CONTRIBUTING.md`)
- [ ] For the integration or the blueprints: pytest, ruff and mypy pass (see `CONTRIBUTING.md`)
- [ ] Tried on a Home Assistant host as a local app (see `docs/development.md`): <!-- what was tried and seen -->

## Documents

- [ ] For the app: the version in `nestbox/config.yaml` and its `nestbox/CHANGELOG.md` entry
- [ ] For the integration: the version in `custom_components/nestbox/manifest.json`
- [ ] `README.md` with `README.zh-TW.md`, `nestbox/DOCS.md`, `nestbox/translations/en.yaml` and `docs/development.md` changed where the change reaches them, or not reached

## For the changelog

<!-- The entry for nestbox/CHANGELOG.md, as the app's users should read it. -->

## Public text

- [ ] No personal data, machine names or private references in the patch or the commit messages

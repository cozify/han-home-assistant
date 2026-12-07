# AGENTS.md

How to work on this repository: the Cozify HAN integration for Home Assistant (domain `cozify_han`),
published through the Home Assistant Marketplace. Read this before changing code or making a release.
Contributors' guidelines are in `.github/CONTRIBUTING.md`.

## Rules

- **Code is always English**: identifiers, comments, docstrings, file names, view paths, option and
  state values. User-facing text lives in `translations/` (en, fi, sv) and `strings.json`; word lists
  that match what users type in their own language are data.
- **This repository is public.** Never commit anything from a real home: serial numbers (`SN-A01-`),
  MAC or IP addresses, Wi-Fi names, people's or place names, appliance lists, dated measurements or
  screenshots of a real installation. Tests use placeholders (`SN-A01-0000`, `example.com`).
- **Commits, pull requests and release notes** describe the change. They do not name tools or
  assistants used to write it.
- Every change comes through a pull request to `main` (squash merge, one approval, checks green).
  Branches: `feature/*`, `release/*`, `hotfix/**`. Feature branches cannot be force-pushed.

## Development flow

- **This repository is the source.** Contributors fork it, work on a branch of their fork and open a
  pull request against `main`. A copy developed elsewhere is never exported over this repository:
  that would overwrite fixes made here.
- **`main` is where development happens** and what releases are made from. Maintainers' own branches
  in this repository are `feature/*` (a change), `release/X.Y.Z` (a release), `hotfix/**` (a fix to
  a released version).
- **Contributors do not change the version** in `manifest.json` or the `CHANGELOG.md` heading; the
  release sets them. A development copy must never carry a version above the next release (a fork
  that reported 1.23.x outranked 1.1.0, and the Marketplace did not offer the update).
- **Versions:** semantic versioning, `X.Y.Z` (Z fixes, Y features, X needs action from users),
  release candidates `X.Y.Z-rcN`, tags without `v`.

## Supported Home Assistant versions

The two latest monthly Home Assistant releases are **supported**: their checks block the merge, and a
break there is fixed. The four releases before them **work**: they are tested, and one that breaks
raises the minimum instead of being fixed. `hacs.json` `homeassistant` is the oldest of the six.

`.github/workflows/tests.yml` runs the full tests on all six releases: up to 2026.10 on
`pytest-homeassistant-custom-component` (it ended at 2026.10.4), from 2026.11 on Home Assistant's own
`pytest-homeassistant`. Never install both in one environment; `tests/common.py` imports the helpers
from whichever is present. `.github/workflows/ha-release-watch.yml` opens an issue when a new Home Assistant release
moves the window or the test package catches up. Moving the window means: the matrix in `tests.yml`,
`hacs.json`, the pin in `requirements_test.txt`, the supported versions in `README.md`, the required
checks on `main` (below), and a release. GitHub disables scheduled workflows in a public repository
after 60 days without activity; if the watch has stopped, enable it again under Actions.

## Checks

- `validate.yml`: `hacs/action` and `hassfest`.
- `tests.yml`: pytest per Home Assistant release and **Dashboard templates**
  (`node tests/js/run-templates.mjs`): it generates the dashboard in every language and runs every
  button-card `[[[ … ]]]` template. A template that throws renders nothing, and no Python test sees it.

**Required on `main`** (ruleset "Protect default branch"): `Hassfest`, `HACS`, `Dashboard templates`
and the checks of the two supported Home Assistant releases (now `pytest (HA 2026.11)` and
`pytest (HA 2026.12)`). When the window moves, change these names in the ruleset once the new checks have passed on that pull request and
before merging it: the pull request no longer runs the old check, so it would wait for it for ever.

## Marketplace requirements

- `hacs.json` in the root, `name` and `homeassistant` (the minimum version) set.
- `manifest.json`: `domain`, `documentation`, `issue_tracker`, `codeowners`, `name`, `version`.
  `version` must equal the release tag and the top `## X.Y.Z – date` heading of `CHANGELOG.md`
  (`tests/test_version.py` checks this). Versions sort in AwesomeVersion order:
  `1.0.14 < 1.1.0-rc1 < 1.1.0`.
- Brand images in `custom_components/cozify_han/brand/`.
- **Users get the latest published GitHub release.** A tag alone is not shown. The release body is
  what Home Assistant shows as the update notes; the changelog file is not read.
- The Marketplace catalog refreshes about every 4 hours and Home Assistant reads it about every 6
  hours, so a release reaches users within about 10 hours. An update needs a restart.

## Making a release

1. Make `release/X.Y.Z` from `main` and open a pull request from it to `main`. Fixes found while
   testing the release candidate go into this branch.
2. Set the version in `manifest.json` and the `CHANGELOG.md` heading.
3. **Release candidate:** version `X.Y.Z-rcN`. Publish a GitHub **pre-release** with tag `X.Y.Z-rcN`
   from the release branch and the body from `python3 tools/release_notes.py X.Y.Z-rcN`. Testers turn
   on the repository's Pre-release switch in the Marketplace; nobody else is offered it. Test on a
   real Cozify HAN, upgrading from the previous release: entities, history, the Energy dashboard,
   the live stream.
4. **Final, only after the release candidate has been tested on a real Cozify HAN and a maintainer
   has said to release:** version `X.Y.Z` in `manifest.json` and the changelog, squash-merge the pull request,
   then publish a regular GitHub release with tag `X.Y.Z` on `main` and the body from
   `python3 tools/release_notes.py X.Y.Z`. Tags have no `v` prefix.
5. Version tags cannot be changed or deleted except by organisation admins. Do not reuse a version.

Before tagging, check the diff for private details and non-English code (see Rules).

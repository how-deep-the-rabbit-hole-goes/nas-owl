# Contributing

Bug reports, reports from other My Cloud OS 5 models and pull requests are welcome.

Please be kind and constructive; see the [code of conduct](CODE_OF_CONDUCT.md).

## Reporting bugs

Use the issue form and include the versions (Home Assistant, integration, NAS app, NAS model and firmware) and the diagnostics
file: Settings → Devices & services → NAS Owl → ⋮ → Download diagnostics. Diagnostics contain no passwords and no full serial
numbers, but please look through them before uploading. Security issues: see [SECURITY.md](SECURITY.md).

## Layout

| Path | Content |
|---|---|
| `custom_components/nas_owl/` | the integration (Python 3.14, Home Assistant 2026.11), incl. `frontend/nas-owl-card.js` and `brand/` icons |
| `card/` | card tests (`node --test`) and a demo page with simulated states (`card/demo/index.html`, `?lang=en`) |
| `nas-app/nas_owl/` | the NAS app: POSIX sh for BusyBox 1.30.1, no awk, no `mdadm -D` |
| `nas-app/build.sh` | builds the `.bin` with WD's `mksapkg-OS5`, which is not part of this project and must not be redistributed |
| `tests/unit/`, `tests/ha/` | tests without and with Home Assistant (`pytest-homeassistant`) |
| `tests/fixtures/` | md RAID fixtures (`/proc`, `/sys`, expected `status.json`) and `smartctl` outputs |
| `tools/` | `deploy_ha.sh` (install a git tag over SSH), `make_icons.py` (logo and all icons from one shape list) |

## Checks

All of these run in GitHub Actions for every pull request. [tests/README.md](tests/README.md) shows how to run them in
throwaway containers.

| Check | Command |
|---|---|
| Lint | `ruff check .` |
| Python tests (with and without Home Assistant) | `pip install "pytest-homeassistant==2026.11.0" && python -m pytest -q tests` |
| Card and NAS app page | `node --test card/test/card.test.mjs nas-app/tests/page.test.mjs` |
| NAS app under BusyBox 1.30.1 | `sh nas-app/tests/run_busybox.sh` (Docker; download the BusyBox package first, see [tests/README.md](tests/README.md)) |
| Shell lint | `shellcheck -s sh -S warning -e SC1091,SC2034,SC2154,SC3067 nas-app/nas_owl/*.sh` |
| hassfest | `docker run --rm -v "$PWD":/github/workspace ghcr.io/home-assistant/hassfest` |

## Guidelines

- One topic per pull request, with tests for new behavior.
- User-facing texts go into `translations/en.json` and `translations/de.json`; a test checks that both have the same keys.
- The NAS app must not wake sleeping disks and writes only to RAM while running; tests check both.
- Test data must not contain real serial numbers, MAC or IP addresses, host names or user names. Use made-up values such as
  `WD-WX12D1234567` or `192.168.1.20`.
- Add a line to [CHANGELOG.md](CHANGELOG.md) under "Unreleased".
- Log messages of the integration are English; the NAS app still logs in German. Many code comments and docstrings are
  German too. English is welcome in new code, and old comments can be translated along the way.

## Versions and releases

- [Semantic Versioning](https://semver.org/). The integration (`manifest.json`, `CARD_VERSION` in the card, `pyproject.toml`,
  the READMEs, the installation guides) and the
  NAS app (`nas-app/nas_owl/apkg.rc`, `NAS_APP_VERSION` in `const.py`) have separate version numbers;
  `tests/unit/test_static_files.py` checks that they match the docs.
- A release is tagged `vX.Y.Z` with the integration version. HACS installs the integration from the tag. The NAS app package
  (`.bin` plus `.sha256`, built locally with `nas-app/build.sh`) is attached to the release by hand.
- Release checklist: bump the versions, move "Unreleased" in the changelog to the new version, run all checks, tag, publish
  the GitHub release with notes and the NAS app package.

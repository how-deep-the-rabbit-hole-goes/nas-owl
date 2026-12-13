# Tests

All checks run in throwaway containers and write nothing outside the project folder. Runs that need no download use
`--network none`. GitHub Actions runs the same checks in `.github/workflows/tests.yaml` and `validate.yaml`.

| What | Command (in the project folder) | Needs |
|---|---|---|
| NAS app under BusyBox 1.30.1 without awk: collector against 14 fixtures, SMART logic, start/stop, lock, agent, mDNS, RAM only | `sh nas-app/tests/run_busybox.sh` | image `debian:bullseye`, BusyBox package (see below) |
| Python tests, with and without Home Assistant: parser with the md fixtures, HTTP and TLS, alarm rules, static checks, config flow, coordinator, entities, alarms, card resource | see below | `pytest-homeassistant==2026.11.0` (download) |
| Card helper functions, script of the NAS app page | `docker run --rm --network none -v "$PWD":/src:ro -w /src node:22-alpine node --test card/test/card.test.mjs nas-app/tests/page.test.mjs` | image `node:22-alpine` |
| shellcheck (NAS app) | `docker run --rm --network none -v "$PWD/nas-app":/mnt:ro koalaman/shellcheck-alpine:stable sh -c 'shellcheck -s sh -S warning -e SC1091,SC2034,SC2154,SC3067 /mnt/nas_owl/*.sh'` | image `koalaman/shellcheck-alpine` |
| ruff (lint, same version as CI) | `docker run --rm -e RUFF_CACHE_DIR=/tmp/rc -v "$PWD":/src:ro -w /src python:3.14-alpine sh -c 'pip install ruff==0.17.6 && ruff check .'` | download from PyPI (about 12 MB) |
| hassfest (Home Assistant's own integration check) | `docker run --rm --platform linux/amd64 --network none -v "$PWD":/github/workspace:ro ghcr.io/home-assistant/hassfest:latest` | image `ghcr.io/home-assistant/hassfest` (amd64 only, about 150 MB) |

## BusyBox package for the NAS app tests

`run_busybox.sh` expects Debian's BusyBox 1.30.1, the version on the NAS, at `.cache/deb/busybox_1.30.1-6+deb11u1_amd64.deb`.
Download it once (this is what CI does):

```bash
mkdir -p .cache/deb && docker run --rm -v "$PWD/.cache/deb":/deb debian:bullseye bash -c \
  "printf 'deb http://archive.debian.org/debian bullseye main\n' > /etc/apt/sources.list && apt-get update && cd /deb && apt-get download busybox && mv busybox_*.deb busybox_1.30.1-6+deb11u1_amd64.deb"
```

## Python tests

The tests in `tests/unit` also run without Home Assistant; `tests/ha` needs it. Both together:

```bash
docker run --rm -v "$PWD":/src:ro -w /src -e PYTHONDONTWRITEBYTECODE=1 python:3.14-alpine sh -c 'pip install --no-cache-dir "pytest-homeassistant==2026.11.0" && python -m pytest -q tests'
```

`pytest-homeassistant` pulls in Home Assistant itself (about 68 MB plus around 125 packages, all as wheels from PyPI), and every
run in a throwaway container downloads it again. `pyproject.toml` sets `-p no:respx` (otherwise importing Home Assistant fails)
and `asyncio_mode = "auto"`. The HTTP tests in `tests/unit/test_api.py` open sockets on 127.0.0.1 only (`socket_enabled`).

Only the tests without Home Assistant:

```bash
docker run --rm -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD":/src:ro -w /src python:3.14-alpine sh -c 'pip install --no-cache-dir pytest aiohttp && python -m pytest -q --rootdir=/src -c /dev/null tests/unit -p no:cacheprovider'
```

Without the `cryptography` package the TLS tests are skipped.

## Fixtures

`tests/fixtures/md/<case>/` holds `proc/` and `sys/` as on a NAS, plus `df.txt` and `expected.json`. The BusyBox tests run
the real collector over every case and compare its output with `expected.json` (`generated_at` set to zero). The Python
tests read the same `expected.json` files and check what the integration makes of them.

- Cases 01–09 are modeled on documented `/proc/mdstat` and `md` sysfs layouts (degraded, rebuilding, checking and more).
- Case 10 is the layout of a real EX2 Ultra, with serial numbers replaced.
- Cases 11–14 cover a full volume, hostile values, a missing `/proc/mdstat` and RAID 5.

All serial numbers, WWNs and host names in the fixtures are made up.

If the collector changes on purpose: run `sh nas-app/tests/run_busybox.sh`, review the new output in
`.cache/test-out/busybox/lauf2/collect/<case>.json` and take it over as `expected.json`.

## Agent stand-ins

`nas-app/tests/dummies/` holds three tiny programs that stand in for the SMART Sniffer agent; see the README there and
`make_dummies.py`, which builds them.

## Deploy script

`tools/deploy_ha.sh --dry-run` shows what would happen without connecting. The script was tested against a simulated Home
Assistant folder (stand-ins for ssh, sudo, bash and `ha`): backup, exchange of exactly the files of the tag, other
integrations untouched, configuration check, restart only with `--restart`, unsafe paths rejected.

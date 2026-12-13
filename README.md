<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg">
    <img src="docs/images/logo.svg" alt="NAS Owl logo: an owl whose eyes are hard disks" width="128" height="128">
  </picture>
</p>

<h1 align="center">NAS Owl</h1>

<p align="center">
  <b>Keeps an eye on your WD My Cloud.</b><br>
  RAID, volume and disk health of a WD My Cloud with My Cloud OS 5 in Home Assistant,<br>
  with a dashboard card and alarms. Local only: no NAS login, no SSH, no cloud.
</p>

<p align="center">
  <a href="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/validate.yaml"><img src="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/validate.yaml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/tests.yaml"><img src="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/actions/workflows/tests.yaml/badge.svg" alt="Tests"></a>
  <a href="https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases/latest"><img src="https://img.shields.io/github/v/release/how-deep-the-rabbit-hole-goes/nas-owl" alt="Latest release"></a>
  <a href="https://hacs.xyz/docs/faq/custom_repositories/"><img src="https://img.shields.io/badge/HACS-custom-41BDF5.svg" alt="HACS custom repository"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2026.11%2B-18BCF2.svg" alt="Home Assistant 2026.11 or newer">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License: MIT"></a>
</p>

<p align="center">English · <a href="README.de.md">Deutsch</a></p>

**Version:** integration 2.0.1, NAS app 1.0.4

> Unofficial community project. Not affiliated with, endorsed or supported by Western Digital.
> WD, Western Digital and My Cloud are trademarks of Western Digital Corporation or its affiliates.
> SMART Sniffer is a project of DAB-LABS; Home Assistant is a project of the Open Home Foundation.
> No warranty. NAS Owl tells you when something goes wrong; it does not replace a backup.

![The NAS Owl card in four simulated states: healthy, rebuilding, degraded with a faulty disk, NAS app unreachable](docs/images/card-en.png)

## Contents

- [Why NAS Owl?](#why-nas-owl)
- [Features](#features)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Entities](#entities)
- [Alarms](#alarms)
- [FAQ](#faq)
- [Limitations](#limitations)
- [Privacy and security](#privacy-and-security)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [Credits](#credits)
- [License](#license)

## Why NAS Owl?

A WD My Cloud shows its RAID state only in its own dashboard, behind an admin login. When a disk fails, a RAID 1 keeps
running without a word, until the second disk fails too. NAS Owl brings that state into Home Assistant: you see it on a
dashboard card, and you get an alarm when a RAID is degraded, a rebuild runs, a volume fills up or the NAS stops answering.

It does this without storing a NAS password, without SSH and without waking sleeping disks. A small app on the NAS reads the
kernel's own view of the RAID and publishes it as a file in the local network. Home Assistant reads that file.

## Features

- **RAID (md):** state of every array, members like `[UU]`, rebuild and check progress with finish time, missing and faulty
  disks, read errors, mismatches after a check.
- **Volumes:** used, free and total space; alarm when a volume gets full.
- **Disks:** last activity, plus temperature and SMART values from [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer)
  or basic values from the NAS app. Sleeping disks are never woken up.
- **Alarms:** event `nas_owl_alarm`, Home Assistant notification, optional push to notify services or scripts. Active alarms
  survive a Home Assistant restart without a second push; resolved alarms report "back to normal".
- **Card** `custom:nas-owl-card`, registered by the integration, with a visual editor. Shows RAID, volumes and disks at a
  glance.
- **Setup:** discovery via mDNS or DHCP, manual setup by address, optional HTTPS with a certificate check, reconfiguration,
  diagnostics, update entity for the NAS app and a repair issue when the NAS app is newer than the integration.
- **NAS app page** in the WD dashboard: status at a glance, plus settings behind the dashboard login (write interval,
  SMART interval, mDNS announcement).
- **Languages:** English and German.

## How it works

```
NAS (My Cloud OS 5)                                  Home Assistant
┌───────────────────────────────────────┐            ┌─────────────────────────────────────┐
│ app nas_owl (installed via dashboard) │ HTTP/HTTPS │ integration nas_owl (local polling) │
│  /proc/mdstat, /sys/block/md*, df     │ ─────────▶ │  sensors, binary sensors, update    │
│  → /var/www/nas_owl/status.json (RAM) │  GET 1/min │  alarms (event, notification, push) │
│  mDNS _nas-owl._tcp via WD's Avahi    │            │  card custom:nas-owl-card           │
│  optional: starts the SMART Sniffer   │            └─────────────────────────────────────┘
│  agent                                │
└───────────────────────────────────────┘
```

The NAS app is a small POSIX shell app for WD's BusyBox. It only reads kernel memory (`/proc`, `/sys`), writes only to RAM
while running (except when you save its settings) and serves `status.json` through WD's own web server. The integration reads that file once a minute.
The data format is documented in [docs/status-json.md](docs/status-json.md).

## Requirements

- WD My Cloud with **My Cloud OS 5**. The ready-made NAS app package is for the **My Cloud EX2 Ultra** (tested with firmware
  5.33.102 and 5.33.103, 2 × WD40EFAX in RAID 1). Other OS 5 models need their own package build and are untested.
- **Home Assistant 2026.11** or newer that reaches WD's web server in the local network: port 80, or port 8543 with HTTPS.
- Optional: [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) for disk temperature and full SMART values. The NAS app
  can start its agent on the NAS.

## Installation

1. **NAS app:** download `MyCloudEX2Ultra_nas_owl_<version>.bin` and its `.sha256` from the
   [latest release](https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases/latest) and compare the checksum. Then WD dashboard →
   Apps → **Install an App manually**. Check: `http://<NAS-IP>/nas_owl/status.json` shows a JSON file.
2. **Integration:** Settings → Marketplace (HACS) → "Add from link" → `https://github.com/how-deep-the-rabbit-hole-goes/nas-owl` → install,
   then restart Home Assistant. Without HACS, copy `custom_components/nas_owl` to `/config/custom_components/` and restart.
3. **Set up:** Settings → Devices & services → "NAS Owl discovered" → Configure. Or add it by address:

   [![Open your Home Assistant instance and start setting up NAS Owl.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=nas_owl)
4. **Card:** edit a dashboard → add card → "NAS Owl".

The [installation guide](docs/INSTALLATION.en.md) ([Deutsch](docs/INSTALLATION.de.md)) covers checks on the NAS,
SMART Sniffer, all alarms, updates, troubleshooting and uninstalling.

## Configuration

Setup asks for the address of the NAS (port 80 by default) and, if SMART Sniffer is set up, for the source of the disk values.

**HTTPS (optional):** with **Use HTTPS** NAS Owl connects to port 8543 of WD's web server and asks how the certificate is
checked on every request:

| Check | When to use it |
|---|---|
| Public CAs and the certificate name | recommended; WD renews its Let's Encrypt certificate by itself |
| Pinned SHA-256 fingerprint | self-signed certificates; reconfigure after a certificate change |
| Custom CA | certificates from your own certificate authority |

Settings → Devices & services → NAS Owl → **Configure**:

| Option | Default | Meaning |
|---|---|---|
| Source of the disk values | SMART Sniffer if set up | SMART Sniffer devices or basic values from the NAS app |
| Show alarms as Home Assistant notifications | on | persistent notification in Home Assistant |
| Minimum severity to notify | warning | info also reports NAS restarts, critical only failures |
| Also send to (notify services or scripts) | – | comma-separated notify services or scripts, e.g. `notify.mobile_app_my_phone` |
| Volume full at | 90 % | critical from 98 % |
| Disk too hot at | 55 °C | only with the NAS app as disk source |
| NAS app unreachable after | 15 min | |

## Entities

NAS Owl creates one device per NAS. Names follow the NAS, the array, the volume or the disk, for example
`sensor.mycloudex2ultra_raid_md1` or `sensor.mycloudex2ultra_sda_last_active`.

| Group | Entities | Notes |
|---|---|---|
| NAS | RAID problem, NAS app reachable, active alarms, last update, NAS app (update) | SMART Sniffer agent if the NAS app starts it |
| Per RAID array | state, missing disks, progress, finished at, sync action | sync speed and mismatches are disabled by default |
| Per volume | used (%), used space, free space, size | |
| Per disk | last active | reads and writes are disabled by default |
| Per disk, NAS app as disk source | temperature, power-on hours, reallocated sectors, pending sectors, uncorrectable errors, SMART | with SMART Sniffer, these values come from its own entities |

## Alarms

| Alarm | Severity |
|---|---|
| RAID degraded, inactive or missing | critical |
| Rebuild running, with progress and finish time | warning |
| Member disk faulty | critical |
| Read errors or bad blocks of a member disk | warning |
| Mismatches after a check | warning |
| Volume full (default 90 %, critical from 98 %) | warning |
| SMART failed or SMART warnings (NAS app as disk source) | critical / warning |
| Disk too hot (default 55 °C, NAS app as disk source) | warning |
| SMART Sniffer agent not running (only if the NAS app starts it) | warning |
| NAS app unreachable (default 15 min) | critical |
| NAS restarted | info |

Every alarm is also fired as event `nas_owl_alarm` (`state`, `alarm`, `severity`, `title`, `message`, `array`, `disk`, `volume`).
Example automation:

```yaml
triggers:
  - trigger: event
    event_type: nas_owl_alarm
    event_data: {severity: critical, state: "on"}
actions:
  - action: notify.notify
    data: {title: "{{ trigger.event.data.title }}", message: "{{ trigger.event.data.message }}"}
```

When each alarm fires and how it is resolved is described in the [installation guide](docs/INSTALLATION.en.md).

## FAQ

**Does NAS Owl wake up sleeping disks?**
No. The NAS app reads only kernel memory (`/proc`, `/sys`) and writes only to RAM. Disk values are refreshed only while a disk
is awake anyway. Only saving the settings on the NAS app page writes to the disks, once.

**Why an app on the NAS instead of SSH or WD's API?**
My Cloud OS 5 has no documented local API for the RAID state, and SSH would mean storing a root password in Home Assistant.
The app needs no login at all: it publishes a read-only file, and Home Assistant never acts on the NAS.

**Do I need SMART Sniffer?**
No. Without it, the NAS app reads basic SMART values and the temperature itself. With it, you get the full SMART data, and
NAS Owl links its disks to the SMART Sniffer devices.

**HTTP or HTTPS?**
Both work in the local network. HTTPS (port 8543) protects against a device that pretends to be the NAS; with WD's own
certificate the check needs no maintenance.

**What happens after a WD firmware update?**
Firmware updates can remove apps. NAS Owl then raises the alarm "NAS app unreachable"; reinstall the `.bin` you kept.

**Does it work with other models?**
The NAS app is plain POSIX shell and should run on other My Cloud OS 5 models, but each model needs its own package build
and none is tested yet. My Cloud Home and OS 3 devices are not supported. Reports are welcome.

## Limitations

- Only My Cloud OS 5. My Cloud Home and OS 3 devices are not supported.
- The NAS app is installed by hand from a `.bin`. WD firmware updates can remove apps: keep the file and reinstall it.
- `status.json` is readable in the local network without login, with or without HTTPS. It contains no full serial numbers
  (only a hash and the last 4 characters), no IP addresses and no user names.
- HTTPS uses WD's web server on port 8543, seen on an EX2 Ultra with firmware 5.33.103. Other models and settings are
  untested.
- The NAS app writes its file every 5 minutes by default (1 to 15 minutes on the NAS app page, every minute during a
  rebuild), so an alarm can take up to about that long.
- Disk values are only refreshed while a disk is awake. Without SMART Sniffer the app reads only basic SMART values.
- Entities are tied to the kernel disk names (`sda`, `sdb`).
- WD has committed to My Cloud OS 5 updates only until the end of 2026; later firmware changes could affect the app.

## Privacy and security

Everything stays local: Home Assistant reads one JSON file from the NAS, optionally over HTTPS with a certificate check.
There is no cloud service, no account and no telemetry, and no credentials are stored. How NAS Owl handles untrusted input
and how to report a vulnerability is described in [SECURITY.md](SECURITY.md).

## Documentation

| Document | Content |
|---|---|
| [docs/INSTALLATION.en.md](docs/INSTALLATION.en.md) · [Deutsch](docs/INSTALLATION.de.md) | installation, card, alarms, updates, troubleshooting, uninstall |
| [docs/status-json.md](docs/status-json.md) | data format of `status.json` |
| [CHANGELOG.md](CHANGELOG.md) | changes per version |
| [CONTRIBUTING.md](CONTRIBUTING.md) | development, tests, releases |
| [SECURITY.md](SECURITY.md) | security model and reporting vulnerabilities |

## Contributing

Bug reports, test reports from other My Cloud models and pull requests are welcome. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) first; it explains the project layout, the tests and how to build the NAS app.

## Credits

- The idea for NAS Owl came from Thomas. Thank you!
- [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) by DAB-LABS provides the full SMART data.
- [Home Assistant](https://www.home-assistant.io/) and its community make integrations like this possible.

## License

MIT, see [LICENSE](LICENSE). This includes the logo.

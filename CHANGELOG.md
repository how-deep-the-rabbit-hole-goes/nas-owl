# Changelog

All notable changes are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the
project uses [Semantic Versioning](https://semver.org/). Version numbers are those of the integration; the NAS app has its own
version number, noted per entry.

## [Unreleased]

## [2.0.1] - 2026-12-13

NAS app 1.0.4.

### Added

- Settings on the NAS app page: write interval (1 to 15 minutes), interval of the app's own SMART queries (10 to 120 minutes)
  and the mDNS announcement. Open it in the WD dashboard with Apps → NAS Owl → Configure. Saving works only behind the
  dashboard login; the values are kept in `<volume>/.nas_owl/settings` and apply at once, without restarting the app.
- `status.json` has a new field `settings` with these values.

### Changed

- The update entity offers NAS app 1.0.4.
- The German setup dialog, update notes and guides use the button names of the German WD dashboard.

## [2.0.0] - 2026-12-10

NAS app 1.0.3. **Breaking:** the project is now called NAS Owl (new domain `nas_owl`); see "Changed" for the switch.

### Added

- Logo and icons: an owl whose eyes are disks with a status LED, for light and dark themes, drawn by `tools/make_icons.py`.
- README in English and German with logo, screenshots, entities, alarms, FAQ and credits; contributing guide, security
  policy and issue templates.
- CI with hassfest, HACS validation, ruff, the Python tests with and without Home Assistant, the card tests, the NAS app tests
  under BusyBox and shellcheck.
- The card demo page (`card/demo/index.html`) switches to English with `?lang=en`.
- Optional HTTPS (WD's web server on port 8543) with a certificate check on every request: public CAs and the certificate
  name, a pinned SHA-256 fingerprint or a custom CA. A failed check shows a repair issue.

### Changed

- **Renamed from WD-NAS to NAS Owl:** domain `nas_owl`, card `custom:nas-owl-card`, event `nas_owl_alarm`, mDNS service
  `_nas-owl._tcp`, NAS app package `nas_owl` with `status.json` at `/nas_owl/status.json` and its device ID in
  `<volume>/.nas_owl`. There is no automatic migration: remove the old integration and the old NAS app first, then install
  NAS Owl and set it up again. Removing the old integration first keeps the generated entity IDs.
- NAS app 1.0.3: the disk serial hash uses the prefix `nas_owl:`. The SMART Sniffer agent autostart works on its own.
- The project lives at `https://github.com/how-deep-the-rabbit-hole-goes/nas-owl`.
- Setup dialog: the example address is generic.
- `tools/deploy_ha.sh`: default backup folder `nas_owl_backup`.

### Fixed

- `status.json` is read to the end. Over HTTPS the file often arrives in more than one piece, and reading only the first
  piece failed with "invalid response". The 256 KiB limit still applies.

### Security

- Setup and reconfiguration accept only a host name or an IP address; URLs, paths, ports and user names in the host field
  are rejected.

Versions 1.0.0 to 1.0.4 were private releases under the name WD-NAS; they have no public tags.

## 1.0.4 - 2026-11-20

Integration only; NAS app stays 1.0.2.

- Integration: persists the last seen status anchor (`last_key`, `seen_at`, `previous_uptime_s`) across Home Assistant restarts.
  After a restart, "last active" (`disk_*_last_active`) and "last update" (`last_update`) no longer jump briefly to the HA startup
  time when reading an unchanged `status.json`, and a new `status.json` written during the restart is anchored via `uptime_s`
  without relying on the NAS wall clock.

## 1.0.3 - 2026-11-09

Integration only; NAS app stays 1.0.2.

- Integration and NAS app now have their own version numbers. A change to the integration or card alone
  no longer needs a new NAS app (the update entity still offers the NAS app version the integration knows).
- Card: shows the full disk model from the mapped SMART Sniffer device (Linux cuts it to 16 characters,
  e.g. "WDC WD40EFAX-68J"); only if the full name starts with the short one.
- `tools/deploy_ha.sh`: installs the integration from a git tag over SSH on Home Assistant OS (backup of the installed
  version, swap, `ha core check`, restart only with `--restart`), for installs without HACS.

## 1.0.2 - 2026-11-09

NAS app 1.0.2.

- NAS app: after starting the SMART Sniffer agent, the app rewrites `status.json` right away. Before, the first file after a
  boot or app restart showed the agent as not running for up to 5 minutes.
- Integration: DHCP discovery as a fallback without mDNS and to follow a new IP address. It matches WD devices
  (MAC prefix `00:00:C0`) with an OS 5 default name (`MyCloud…` without a hyphen, so no My Cloud Home) and only continues
  if the WD-NAS app answers. A port set by hand is kept.
- Validated with hassfest (no errors, no warnings).

## 1.0.1 - 2026-11-09

NAS app 1.0.1.

- NAS app: the WD firmware has no `sha256sum`; the serial hash now also uses `openssl` or `python3`,
  and the app always reports the last 4 characters of each disk serial (`serial_tail`).
- Integration: disks are matched to SMART Sniffer devices by serial hash or, if missing, by the last 4 characters plus model
  (unique matches only). Attribute `serial_tail` on the "last active" sensor.

## 1.0.0 - 2026-11-09

First version of WD-NAS (NAS app 1.0.0, package ID `wd_nas`).

- NAS app: RAID/volume/disk collector without awk and without `mdadm -D`, status.json in RAM, 60 s interval while a
  sync runs, device ID, mDNS announcement via Avahi, optional SMART Sniffer agent autostart (agent output now in RAM),
  optional own SMART basic values that never wake a sleeping disk.
- Integration: zeroconf + manual setup, guided app installation, SMART Sniffer or app as disk source, reconfigure flow,
  options for alarms, entities per array/volume/disk, update entity, diagnostics, repair issue for unknown schema.
- Alarms: event `wd_nas_alarm`, Home Assistant notifications, optional push to notify services/scripts, stored across restarts.
- Card `custom:wd-nas-card` bundled with the integration.

[Unreleased]: https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/compare/v2.0.1...HEAD
[2.0.1]: https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases/tag/v2.0.1
[2.0.0]: https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases/tag/v2.0.0

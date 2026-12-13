# NAS Owl – Installation guide (version 2.0.1)

> The integration and the NAS app have their own version numbers. This guide covers integration 2.0.1 with NAS app 1.0.4.
> Deutsche Fassung: [INSTALLATION.de.md](INSTALLATION.de.md).

NAS Owl shows the state of the RAID arrays, volumes and disks of a WD My Cloud running My Cloud OS 5 in Home Assistant,
with its own dashboard card and NAS alarms. Tested setup: **My Cloud EX2 Ultra** (firmware 5.33.102 and 5.33.103, 2 × WD40EFAX in RAID 1).
Unofficial community project, not affiliated with Western Digital, DAB-LABS (SMART Sniffer) or Home Assistant.
No warranty; this does not replace a backup.

> Notation: commands for the **NAS** are in `text` blocks; you type them yourself in an SSH session (user `sshd`).
> All NAS commands here only read, unless stated otherwise. Replace `<NAS-IP>` with the address of your NAS.
> SSH is only needed for checks and for the optional SMART Sniffer agent.

## Overview

| Part | Where | What |
|---|---|---|
| NAS app `nas_owl` | NAS (WD dashboard → Apps) | writes `status.json` to RAM every 5 minutes (adjustable, every minute during a rebuild); optionally starts the SMART Sniffer agent; announces itself via mDNS (can be turned off) |
| Integration `nas_owl` | Home Assistant | reads `http://<NAS-IP>/nas_owl/status.json` (with HTTPS `https://<NAS-IP>:8543/…`) every minute (no login, read only), entities, alarms |
| Card `custom:nas-owl-card` | Home Assistant | shipped with the integration, nothing extra to install |

What the app does on the NAS, and what it does not:
- It only reads kernel memory (`/proc/mdstat`, `/sys/block/md*`, `/proc/mounts`) and the usage counters of the volumes.
  No `mdadm -D` (it reads from the disks), no awk (not available on the NAS).
- While running it only writes to RAM (`/tmp/nas_owl.d`, `/var/www/nas_owl`, `/etc/avahi/services`). It writes to the data
  volume only for the device ID `/mnt/HD/HD_a2/.nas_owl/id` on first start and when someone saves settings on the NAS app
  page (`/mnt/HD/HD_a2/.nas_owl/settings`, see part G).
- Its loop runs from a copy in RAM and reads nothing from the data volume. Its log is in RAM.
- It starts the optional SMART Sniffer agent with its output in RAM (`/tmp/nas_owl.d/agent.log`).
- Own SMART values (only without SMART Sniffer): `smartctl -d sat -n standby,3`, only if the disk had other I/O since the
  last query, at most every 30 minutes (adjustable). A sleeping disk is never woken up.

## Requirements

- WD My Cloud with **My Cloud OS 5**. Ready-made packages exist for the **EX2 Ultra**; other OS 5 models need their own
  package (part J, untested). The app package needs firmware 5.27.100 or newer; tested are 5.33.102 and 5.33.103.
- **Home Assistant 2026.11** or newer, able to reach the NAS on port 80, or on port 8543 with HTTPS.
- Optional: SSH on the NAS (switch it on in the WD dashboard, user `sshd`) for checks and the SMART Sniffer agent.
- Optional: [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) for disk temperature and SMART values (part B).

## Part A – Install the NAS app

**A1 Get the package.** From the [releases](https://github.com/how-deep-the-rabbit-hole-goes/nas-owl/releases) download the file for your
model, for the EX2 Ultra `MyCloudEX2Ultra_nas_owl_1.0.4.bin`, plus its `.sha256`, into the same folder and check the
checksum (on Linux use `sha256sum -c`):
```bash
shasum -a 256 -c MyCloudEX2Ultra_nas_owl_1.0.4.bin.sha256
```
Expected: `MyCloudEX2Ultra_nas_owl_1.0.4.bin: OK`. Keep the `.bin`: a firmware update can remove apps.

**A2 Install.** WD dashboard → Apps → **Install an App manually** → the `.bin`.
Expected: "NAS Owl" appears in the app list and is switched on. If not, switch it on.

**A3 Check.** Open `http://<NAS-IP>/nas_owl/status.json` in a browser (no login). The file starts with
`{"schema":1,"app":{"name":"nas_owl","version":"1.0.4"}`. More detail via SSH:
```text
cat /tmp/nas_owl.d/log
head -c 400 /var/www/nas_owl/status.json; echo
ls -la /etc/avahi/services/; ps | grep '[a]vahi'
```
Expected:
- log: "Geraete-ID angelegt", "Sammler gestartet (PID …)", "mDNS: _nas-owl._tcp angekuendigt"; with the agent also
  "Agent gestartet (PID …)" and "status.json nach dem Agentstart aktualisiert" (the app logs in German).
- Every disk has `serial_hash` (16 characters) and `serial_tail` (the last 4 characters of the serial number).
  The WD firmware has no `sha256sum`; the app uses `openssl` or `python3` instead.
- If the log says "keine mDNS-Ankuendigung", Avahi is missing. Home Assistant then finds the NAS via DHCP or by IP (part C).

**A4 Real reboot (recommended).** WD dashboard → admin account menu → Reboot. After 5–10 minutes repeat A3.
App and agent start by themselves; after boot the log shows `init.sh`, `stop.sh` and `start.sh`.

## Part B – Optional: SMART Sniffer agent (temperature and SMART values)

Without SMART Sniffer the app provides basic disk values itself. With SMART Sniffer the disk values come from its agent,
and NAS Owl starts the agent at boot.

1. Put the ARM agent (`smartha-agent-linux-arm`) and a `config.yaml` as described by
   [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer) into `/mnt/HD/HD_a2/.smartha/` (writes to the volume).
   The binary must be executable. NAS Owl starts the agent as soon as both exist (on the next app start).
2. In Home Assistant install the **SMART Sniffer** integration and set up the agent (port 9099).
3. Then switch off the agent's own mDNS, otherwise the NAS sooner or later loses its network name
   (part H, "the NAS suddenly shows up as `…-2.local`").

When setting up NAS Owl (part C) choose **SMART Sniffer** as disk source. The integration matches the SMART Sniffer devices
to the disks by the serial hash or, if the NAS provides no hash, by the last 4 characters plus model (unique matches only).

## Part C – Home Assistant integration

**C1 Install the integration.** Recommended: HACS, the Marketplace in Home Assistant. Settings → Marketplace →
"Add from link" → `https://github.com/how-deep-the-rabbit-hole-goes/nas-owl` → install, then restart Home Assistant. HACS then offers
updates of the integration.

Manual alternative: copy the folder `custom_components/nas_owl` from the source archive of a release to
`/config/custom_components/nas_owl` (Samba share, "Advanced SSH & Web Terminal" or "Studio Code Server" add-on), then
restart Home Assistant. From a git checkout, `tools/deploy_ha.sh` does this over SSH: it backs up the installed version,
swaps the folder, runs the configuration check and restarts only with `--restart`:
```bash
git fetch --tags && HA_SSH=<user>@<ha-host> HA_SSH_KEY=<key> sh tools/deploy_ha.sh <tag> --restart
```

**C2 Set up.** Settings → Devices & services:
- If "NAS Owl discovered" is shown (mDNS or DHCP): **Configure** → confirm.
- Otherwise: **Add integration** → "NAS Owl" → IP address of the NAS, port 80.
- If the NAS answers but the app is missing, the dialog shows the installation steps and "Check again".
- If SMART Sniffer is set up, the dialog asks for the disk source. Recommended: **SMART Sniffer**.
- Optional **Use HTTPS**: Home Assistant then reads the file from port 8543 of WD's web server and shows its certificate.
  Choose the check: **public CA and certificate name** (recommended; WD's Let's Encrypt certificate for a `remotewd.com` name
  renews itself), **pin this certificate** (SHA-256; choose Reconfigure after a certificate change) or **custom CA** (paste the
  CA in PEM format). If the check fails later, Home Assistant shows a repair issue and stops reading the NAS.

DHCP discovery covers WD devices (MAC prefix `00:00:C0`) with an OS 5 default name `MyCloud…` without a hyphen
(e.g. `MyCloudEX2Ultra`) and only continues where the app answers. A My Cloud Home (`MyCloud-XXXXXX`) is not queried.
If the IP of the NAS changes, discovery updates the address in Home Assistant.

**C3 What you get** (device named after the NAS model):

| Entity | Meaning |
|---|---|
| RAID problem (binary sensor) | on for a degraded, missing or inactive array, a rebuild, a faulty member disk, SMART FAILED |
| RAID md1 / RAID md0 | state: OK, degraded, rebuilding, checking … (attributes: members, `[UU]`) |
| RAID md1 progress, … finished at | only during a rebuild, resync or check |
| RAID md1 missing disks | number from `md/degraded` |
| HD_a2 used / free space / used space | volume |
| sda / sdb last active | last disk access (from the NAS counters, 5-minute resolution); helps to find out what wakes the disks |
| Active alarms | number, list in the attribute `alarms` |
| NAS app reachable (diagnostic) | always available; off = no data |
| NAS app (update) | shows a newer app version with a link to the releases |
| SMART Sniffer agent (diagnostic) | is the agent started by the autostart running? |

Disabled by default and available when needed: sync speed, mismatches, reads and writes per disk.

## Part D – Card

Edit dashboard → Add card → "NAS Owl" → choose the NAS. Options: show system arrays (md0), volumes, disks, map SMART Sniffer
devices by hand (otherwise automatic, see part B). With SMART Sniffer the card shows the full disk model; Linux itself only
provides 16 characters. YAML:
```yaml
type: custom:nas-owl-card
device_id: <device ID of the NAS>
show_system: false
```

## Part E – Alarms

Settings → Devices & services → NAS Owl → Configure.

| Alarm | Severity | When |
|---|---|---|
| RAID degraded / inactive / missing | critical | immediately |
| Rebuild running (with progress and remaining time) | warning | immediately; progress updates the notification without a new push |
| Member disk faulty | critical | immediately |
| Read errors / bad blocks of a member disk | warning | immediately |
| Mismatches after a check | warning | immediately |
| Volume full (default 90 %, critical from 98 %) | warning | after 2 readings |
| SMART FAILED / SMART warnings (disk source "app" only) | critical / warning | immediately |
| Disk too hot (default 55 °C, disk source "app" only) | warning | after 2 readings |
| SMART Sniffer agent not running (autostart only) | warning | after 2 readings |
| NAS app unreachable (default 15 min) | critical | after the configured time |
| NAS restarted | info | once |

Every alarm is sent as event `nas_owl_alarm` (`state` on/off, `alarm`, `severity`, `title`, `message`, `array`/`disk`/`volume`).
Optional: Home Assistant notification (on by default) and push to notify services or scripts, e.g.
`notify.mobile_app_<phone>`. Scripts receive `title`, `message`, `severity`, `alarm`, `state` and `nas`.
Resolved alarms report "… back to normal". Active alarms survive a Home Assistant restart without a new push.

Example automation on the event:
```yaml
triggers:
  - trigger: event
    event_type: nas_owl_alarm
    event_data: {severity: critical, state: "on"}
actions:
  - action: notify.notify
    data: {title: "{{ trigger.event.data.title }}", message: "{{ trigger.event.data.message }}"}
```

## Part F – Updates

- **NAS app:** If the app is older than the integration expects, the "NAS app" entity (Settings → Updates) offers an update
  with a link to the releases. Download the new `.bin` there and install it like in A2 with **Install an App manually**.
  The package ID stays the same, so this is a real update: device ID and agent folder are kept, app and agent restart briefly.
  Then A3.
- **Integration:** update it in HACS (Settings → Updates), or replace the folder like in C1; then restart Home Assistant.
- Integration and NAS app have their own versions. A new integration does not always need a new app; the release notes and
  the update entity show which app version it expects.

## Part G – Settings, switches, paths and logs on the NAS

**Settings on the NAS app page.** WD dashboard → Apps → NAS Owl → **Configure** opens the app's page. The settings are below
the status:

| Setting | Choices | Default | Note |
|---|---|---|---|
| Write status.json every | 1, 2, 5, 10, 15 min | 5 min | Home Assistant reports an outage after three times this. During a rebuild or check it stays every minute. |
| SMART values at most every | 10, 15, 30, 60, 120 min | 30 min | Only for the app's own SMART values (without SMART Sniffer). A sleeping disk is never woken up. |
| Announce on the network (mDNS) | on, off | on | Off: Home Assistant finds the NAS only via DHCP (default host name) or by its IP. |

**Speichern** (save) writes `/mnt/HD/HD_a2/.nas_owl/settings` (wakes the disks once) and takes effect at once, without
restarting the app. Saving goes through `settings.php`. That file exists only below `/apps/nas_owl/`, which the NAS serves
only to browsers logged in to the dashboard. It does not exist below the open address `/nas_owl/`, where the page shows no
settings. The page itself is in German.

**Switches.**

| File | Effect (on the next app start) |
|---|---|
| `/mnt/HD/HD_a2/.nas_owl/no-agent-autostart` | do not start or stop the agent |
| `/mnt/HD/HD_a2/.nas_owl/no-smart` | no own SMART queries |

Creating or deleting them writes to the data volume, e.g. `touch /mnt/HD/HD_a2/.nas_owl/no-agent-autostart`; then switch the
app off and on in the dashboard.

| Path | Content |
|---|---|
| `/mnt/HD/HD_a2/Nas_Prog/nas_owl` | the app (installed by the dashboard) |
| `/mnt/HD/HD_a2/.nas_owl/id` | device ID (kept on reinstall, Home Assistant recognizes the NAS again) |
| `/mnt/HD/HD_a2/.nas_owl/settings` | settings from the NAS app page (kept on reinstall; delete it for the defaults from the next start) |
| `/mnt/HD/HD_a2/.smartha/` | optional SMART Sniffer agent with `config.yaml` |
| `/tmp/nas_owl.d/log` | app log (RAM, rotated to `log.1` at 64 KB) |
| `/tmp/nas_owl.d/agent.log` | SMART Sniffer agent output (RAM, trimmed at 256 KB) |
| `/tmp/nas_owl.d/bin/` | RAM copy of the collector |
| `/var/www/nas_owl/status.json` | the data for Home Assistant ([data format](status-json.md)) |
| `/etc/avahi/services/nas_owl.service` | mDNS announcement |

Manual check (writes nothing): `sh /mnt/HD/HD_a2/Nas_Prog/nas_owl/collect.sh --print`

## Part H – Troubleshooting

- **"NAS app unreachable", error `app_not_found`:** app switched off in the dashboard, or removed by a firmware update?
  Then A2 with the kept `.bin`. If the data volume is not mounted (RAID failed), the app cannot run – then exactly this
  alarm is the warning.
- **Error `stale`:** the file is no longer renewed. SSH: `cat /tmp/nas_owl.d/log; ps | grep '[c]ollect.sh'`, then switch
  the app off and on.
- **Not discovered in Home Assistant:** `ls /etc/avahi/services; ps | grep '[a]vahi'`. Without mDNS, DHCP discovery applies
  (default name, see C2); otherwise enter the IP by hand.
- **The NAS suddenly shows up as `…-2.local`** (e.g. `dns-sd -B _nas-owl._tcp local.` on a Mac or
  `avahi-browse -rt _nas-owl._tcp` on Linux shows `MyCloudEX2Ultra-2.local`): the SMART Sniffer agent announces itself
  with its own mDNS under the NAS name, so Avahi renames the NAS (`-2`) to avoid the conflict. Home Assistant
  still finds the NAS, only the name is wrong. Fix: switch off the agent's mDNS (top-level key `mdns`). This command
  replaces an existing `mdns: true` line or appends `mdns: false`; it writes once to the volume and keeps a backup:
  ```text
  cd /mnt/HD/HD_a2/.smartha && { [ -f config.yaml.before-mdns ] || cp -p config.yaml config.yaml.before-mdns; } && if grep -q '^mdns:' config.yaml; then sed -i 's/^mdns:.*/mdns: false/' config.yaml; else printf 'mdns: false\n' >> config.yaml; fi && grep -n -i mdns config.yaml
  ```
  Expected: the last line shows `mdns: false` without indentation. Then switch the app off and on in the dashboard
  (restarts the agent); only a NAS reboot (A4) reliably frees the name. Check on a Mac: `dns-sd -B _smartha._tcp local.`
  shows nothing after at most an hour (cache). The SMART Sniffer integration stays set up; it no longer discovers new
  agents by itself, and if the IP of the NAS changes you update it there by hand. Verified on 2026-11-09 with agent 1.0.0
  on the EX2 Ultra. If the agent no longer starts (log: "Agent laeuft 5 s nach dem Start nicht"), restore the backup
  (`cd /mnt/HD/HD_a2/.smartha && cp -p config.yaml.before-mdns config.yaml`) and switch the app off and on.
- **`serial_hash` is empty:** the firmware has neither `sha256sum` nor `openssl` nor `python3`. Matching to SMART Sniffer then
  uses the last 4 characters and the model; with two identical endings map the devices by hand in the card.
- **Agent does not start:** `tail -n 40 /tmp/nas_owl.d/agent.log`.
- **Before disk actions in the dashboard** (expand, check or format a volume): switch the app off, `pidof smartha-agent-linux-arm`
  must be empty. Before formatting, back up `.smartha` and `.nas_owl`, e.g. from a computer:
  `ssh sshd@<NAS-IP> 'tar cf - -C /mnt/HD/HD_a2 .smartha .nas_owl' > nas-folders-backup.tar`

## Part I – Uninstall

1. Home Assistant: delete the NAS Owl integration (this also removes the card from the resources).
2. WD dashboard: Apps → NAS Owl → Uninstall. This runs `stop.sh` (collector and agent off), `clean.sh`, `remove.sh`.
3. SSH check:
   `ls -ld /mnt/HD/HD_a2/Nas_Prog/nas_owl /var/www/nas_owl /etc/avahi/services/nas_owl.service 2>&1; echo "pidof: $(pidof smartha-agent-linux-arm)"`
4. Optional (writes to the volume): `rm -rf /mnt/HD/HD_a2/.nas_owl` – the NAS then gets a new ID on reinstall.
   The agent folder `.smartha` stays until you delete it yourself.

## Part J – For developers: build and test

WD's build tool `mksapkg-OS5` is not part of this project and must not be redistributed; it belongs to WD's app
development tools, and `build.sh` checks its SHA-256 against the known version. The build runs in a throwaway container
and downloads `libxml2` and `openssl` from archive.debian.org (about 19 MB including the package lists):
```bash
MKSAPKG=/path/to/mksapkg-OS5 sh nas-app/build.sh
```
Result: `nas-app/dist/MyCloudEX2Ultra_nas_owl_<version>.bin` plus `.sha256`. For other OS 5 models prefix `MODEL=<model>`
(untested). Tests: [tests/README.md](../tests/README.md), contributing: [CONTRIBUTING.md](../CONTRIBUTING.md).

## Known limits

- On the EX2 Ultra, requests through WD's web server do not wake the disks (measured with requests every 5 minutes).
  Other models are not measured.
- Avahi and the mDNS announcement work on the EX2 Ultra; other models are untested (fallback: DHCP or IP by hand).
- A real NAS reboot was verified on the EX2 Ultra: app and agent were back by themselves after about a minute.
- `md0` is not in `/proc/swaps` on the EX2 Ultra and therefore shows up as "system".
- Disk names (`sda`, `sdb`) could change in theory; the entities are tied to the name.
- A deliberately removed array stays "missing" until its entity is deleted and the integration reloaded.
- Firmware updates can remove apps: keep the `.bin`, then A2 and A3.
- WD has committed to My Cloud OS 5 updates only until the end of 2026; later firmware changes could affect the app.
- WD40EFAX are SMR disks: a rebuild takes much longer than with CMR disks.
- Port 9099 of the agent answers on the LAN without a password unless a token is set in its `config.yaml`.
  `status.json` is readable on the LAN without login, over plain HTTP unless HTTPS is set up (port 8543, seen on the
  EX2 Ultra with firmware 5.33.103). It contains no full serial numbers (only a hash and the last 4 characters), no IP
  addresses and no user names.

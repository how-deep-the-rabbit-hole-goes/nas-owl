# status.json (schema 1)

Written by the NAS app `nas_owl` to RAM (`/var/www/nas_owl/status.json`) and served by the NAS web server
without login at `http://<nas>/nas_owl/status.json`. Read-only, static file, replaced atomically.

- Rewritten every 300 s (adjustable on the NAS app page), every 60 s while a rebuild, resync, check, repair or
  reshape runs (`interval_s`).
- Contains no full serial numbers, MAC addresses, IP addresses, host names, share or user names.
  Disk serial numbers appear only as `serial_hash` (first 16 hex chars of `sha256("nas_owl:" + serial)`) and as their last 4 characters.
- Sources: `/proc/mdstat`, `/sys/block/md*/md/*`, `/proc/mounts`, `/proc/swaps`, `/sys/block/sd*/stat`,
  `statfs` (via `df -P -k`). No `mdadm` (it reads superblocks from the disks).
- Compatibility: `schema` changes only for breaking changes. New fields may appear at any time.
  Consumers must ignore unknown fields and treat missing ones as `null`.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `schema` | int | `1` |
| `app` | object | `{"name": "nas_owl", "version": "1.0.4"}` |
| `id` | string\|null | random UUID created once by the app, stored in `<volume>/.nas_owl/id` |
| `model` | string\|null | e.g. `MyCloudEX2Ultra` (from `/usr/local/modules/files/model`) |
| `generated_at` | int | NAS clock, Unix seconds (may be wrong right after boot - use `uptime_s` for ordering) |
| `uptime_s` | int | NAS uptime when written |
| `interval_s` | int | current write interval (`settings.interval_s`, or 60 while an array syncs) |
| `smart_source` | `"app"`\|`"off"` | whether the app reads basic disk values itself (off if the SMART Sniffer agent is present) |
| `agent` | object | `{"autostart": bool, "running": bool}` - SMART Sniffer agent started by the app |
| `settings` | object | `{"interval_s": int, "smart_min_age_s": int, "mdns": bool}` - settings from the NAS app page (since NAS app 1.0.4) |
| `arrays` | list | md arrays from `/proc/mdstat` |
| `volumes` | list | mounts below `/mnt/HD/` |
| `disks` | list | disks of the arrays/volumes |

## arrays[]

| Field | Type | Meaning |
|---|---|---|
| `name` | string | `md1` |
| `level` | string\|null | `raid1`, `raid5`, `raid0`, `linear` … |
| `role` | `data`\|`swap`\|`system` | data = mounted below `/mnt/HD/` (also via dm-crypt), swap = in `/proc/swaps` |
| `mount`, `fstype` | string\|null | for data arrays |
| `array_state` | string | sysfs `array_state` (`clean`, `active`, `read-auto`, `inactive` …), `unknown` if unreadable |
| `read_only`, `redundant` | bool\|null | redundant = has `md/degraded` (raid1/4/5/6/10) |
| `metadata`, `raid_disks`, `degraded`, `size_kib`, `component_kib` | | sysfs / mdstat values |
| `mdstat_status` | string\|null | `UU`, `U_` … |
| `sync_action`, `last_sync_action` | string\|null | sysfs values |
| `sync_completed` | string\|null | raw sysfs value: `none`, `delayed` or `"<done> / <total>"` (512-byte sectors, may lag up to 5 min) |
| `sync_speed_kib_s` | int\|null | sysfs `sync_speed` |
| `delayed`, `pending` | bool | `resync=DELAYED` / `resync=PENDING` |
| `progress_label` | string\|null | label in mdstat (`recovery`, `resync`, `check`, `reshape`; a repair shows as `resync`) |
| `progress_pct` | number\|null | live value from `/proc/mdstat` |
| `progress_done_kib`, `progress_total_kib` | int\|null | from mdstat `(done/total)`, KiB |
| `progress_source` | `mdstat`\|`sysfs`\|null | sysfs = only `sync_completed` available; compute `done/total*100` yourself |
| `speed_kib_s` | int\|null | mdstat `speed=` |
| `eta_s` | int\|null | mdstat `finish=` in seconds |
| `mismatch_cnt` | int\|null | sysfs |
| `status` | string | `ok`, `degraded`, `rebuilding`, `rebuild_delayed`, `resyncing`, `resync_delayed`, `resync_pending`, `checking`, `repairing`, `reshaping`, `frozen`, `inactive`, `failed`, `unknown` |
| `members` | list | `{dev, disk, desc_nr, flags, state, slot, errors, recovery_start, bad_blocks, unacked_bad_blocks}`; `desc_nr` is **not** the slot; `flags` are the mdstat markers as letters (`F`, `S`, `W`, `J`, `R`); a disk being rebuilt has `state` `spare` and a numeric `slot` |

Status rules (first match wins): `inactive`/`clear` → inactive; `broken` → failed; sync_action recover → rebuilding
(rebuild_delayed if delayed); resync → resyncing (resync_delayed / resync_pending); check → checking; repair → repairing;
reshape → reshaping; degraded > 0 → degraded; frozen → frozen; PENDING → resync_pending; else ok.

## volumes[]

`{mount, device, md, fstype, size_kib, used_kib, avail_kib}` - `md` is the array behind the mount (also through dm-crypt), `null` for JBOD.
Used percent like `df`: `used / (used + avail)`.

## disks[]

`{name, model, serial_hash, serial_tail, reads, writes, last_io_uptime_s, smart}`

- `serial_hash`: first 16 hex chars of `sha256("nas_owl:" + serial)` - needs `sha256sum`, `openssl` or `python3` on the NAS, otherwise `null`
  (WD firmware 5.33 has no `sha256sum`). `serial_tail`: last 4 characters of the serial. Source: `/sys/block/<disk>/device/vpd_pg80` (RAM).
- `reads`/`writes`: completed I/Os (fields 1 and 5 of `/sys/block/<disk>/stat`).
- `last_io_uptime_s`: NAS uptime when the counters were last seen changing (resolution = write interval), `null` until known.
- `smart` (only when `smart_source` is `app`): `{state, checked_uptime_s, health, temperature, power_on_hours, power_cycle_count,
  reallocated_sector_count, current_pending_sector_count, reported_uncorrectable_errors, model, smr, exit_status}`.
  The app runs `smartctl -d sat -n standby,3 -i -H -A` only if the disk had other I/O since the last query and the last
  query is at least 30 min old. A sleeping disk is never woken; the old values stay.

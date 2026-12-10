"""Datenmodell von status.json (Schema 1) der NAS-App NAS Owl.

Ohne Home Assistant nutzbar: Die Integration, die Tests und Dritte koennen damit die Datei auswerten.
Unbekannte Felder werden ignoriert, fehlende oder falsch getypte Werte werden zu None.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .const import ARRAY_ROLES, ARRAY_STATUSES, MEMBER_FAULT_TOKENS, RUNNING_STATUSES, STALE_GRACE_S, SYNC_ACTIONS

_SAFE_TEXT = re.compile(r"^[A-Za-z0-9_./,:+@= ?-]{1,128}$")
_SLUG = re.compile(r"[^a-z0-9]+")


class InvalidStatusError(ValueError):
    """status.json hat nicht die erwartete Grundform."""


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value >= 0 else None


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if value >= 0 else None


def _str(value: Any) -> str | None:
    if not isinstance(value, str) or not _SAFE_TEXT.match(value):
        return None
    return value


def _bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _choice(value: Any, options: list[str]) -> str | None:
    return value if isinstance(value, str) and value in options else None


def slugify_key(text: str) -> str:
    """Schluessel fuer unique_id/Entitaeten, z. B. '/mnt/HD/HD_a2' -> 'hd_a2'."""
    base = text.rstrip("/").rsplit("/", 1)[-1] or text
    slug = _SLUG.sub("_", base.lower()).strip("_")
    return slug or "volume"


def serial_hash(serial: str) -> str:
    """Wie die NAS-App: erste 16 Hexzeichen von sha256('nas_owl:<seriennummer>').

    Leerzeichen am Rand und doppelte Leerzeichen zaehlen nicht (die Shell trennt nach Woertern).
    """
    normalized = " ".join(serial.split())
    return hashlib.sha256(f"nas_owl:{normalized}".encode()).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class Member:
    """Ein Geraet (Partition) in einem md-Array."""

    dev: str | None
    disk: str | None
    desc_nr: int | None
    flags: str | None
    state: str | None
    slot: str | None
    errors: int | None
    recovery_start: str | None
    bad_blocks: int | None
    unacked_bad_blocks: int | None

    @property
    def tokens(self) -> frozenset[str]:
        return frozenset(t for t in (self.state or "").split(",") if t)

    @property
    def faulty(self) -> bool:
        return bool(self.tokens & MEMBER_FAULT_TOKENS) or "F" in (self.flags or "")

    @property
    def in_sync(self) -> bool:
        return "in_sync" in self.tokens and not self.faulty

    @property
    def rebuilding(self) -> bool:
        # Die Platte im Wiederaufbau steht auf "spare", hat aber schon einen Slot
        return "spare" in self.tokens and self.slot not in (None, "none", "?") and not self.faulty

    @property
    def has_errors(self) -> bool:
        return bool(self.errors) or bool(self.bad_blocks) or bool(self.unacked_bad_blocks)

    @property
    def symbol(self) -> str:
        """Kurzzeichen fuer die Karte: U synchron, R Wiederaufbau, F defekt, S Ersatz, ? unbekannt."""
        if self.faulty:
            return "F"
        if self.in_sync:
            return "U"
        if self.rebuilding:
            return "R"
        if "spare" in self.tokens:
            return "S"
        return "?"

    def as_dict(self) -> dict[str, Any]:
        return {
            "dev": self.dev,
            "disk": self.disk,
            "state": self.state,
            "slot": self.slot,
            "symbol": self.symbol,
            "errors": self.errors,
            "bad_blocks": self.bad_blocks,
        }


@dataclass(frozen=True, slots=True)
class Array:
    """Ein md-RAID-Verbund."""

    name: str
    level: str | None
    role: str
    mount: str | None
    fstype: str | None
    array_state: str | None
    read_only: bool | None
    redundant: bool | None
    raid_disks: int | None
    degraded: int | None
    mdstat_status: str | None
    size_kib: int | None
    sync_action: str | None
    last_sync_action: str | None
    sync_completed: str | None
    sync_speed_kib_s: int | None
    delayed: bool
    pending: bool
    progress_label: str | None
    progress_pct: float | None
    progress_done_kib: int | None
    progress_total_kib: int | None
    progress_source: str | None
    speed_kib_s: int | None
    eta_s: int | None
    mismatch_cnt: int | None
    status: str
    members: tuple[Member, ...] = field(default_factory=tuple)

    @property
    def running(self) -> bool:
        return self.status in RUNNING_STATUSES

    def _sysfs_progress(self) -> tuple[int, int] | None:
        if not self.sync_completed or " / " not in self.sync_completed:
            return None
        done_s, _, total_s = self.sync_completed.partition(" / ")
        if not (done_s.isdigit() and total_s.isdigit()):
            return None
        done, total = int(done_s), int(total_s)
        if total <= 0 or done > total:
            return None
        return done, total

    @property
    def progress(self) -> float | None:
        """Fortschritt in %: live aus /proc/mdstat, sonst aus sysfs sync_completed (hinkt bis 5 min nach)."""
        if not self.running or self.status in ("rebuild_delayed", "resync_delayed"):
            return None
        if self.progress_pct is not None:
            return round(min(self.progress_pct, 100.0), 1)
        sysfs = self._sysfs_progress()
        if sysfs is None:
            return None
        done, total = sysfs
        return round(done * 100.0 / total, 1)

    @property
    def remaining_s(self) -> int | None:
        """Restzeit in s: aus mdstat 'finish=', sonst (gesamt - fertig) / 2 / Tempo (Sektoren, KiB/s)."""
        if self.progress is None:
            return None
        if self.eta_s is not None:
            return self.eta_s
        sysfs = self._sysfs_progress()
        speed = self.sync_speed_kib_s
        if sysfs is None or not speed:
            return None
        done, total = sysfs
        return int((total - done) / 2 / speed)

    @property
    def speed(self) -> int | None:
        if not self.running:
            return None
        return self.speed_kib_s if self.speed_kib_s is not None else self.sync_speed_kib_s

    @property
    def faulty_members(self) -> list[Member]:
        return [m for m in self.members if m.faulty]

    def as_attributes(self) -> dict[str, Any]:
        return {
            "array": self.name,
            "role": self.role,
            "level": self.level,
            "mount": self.mount,
            "array_state": self.array_state,
            "mdstat_status": self.mdstat_status,
            "raid_disks": self.raid_disks,
            "degraded_count": self.degraded,
            "sync_action": self.sync_action,
            "last_sync_action": self.last_sync_action,
            "members": [m.as_dict() for m in self.members],
        }


@dataclass(frozen=True, slots=True)
class Volume:
    """Ein eingehaengtes Datenvolume unter /mnt/HD/."""

    mount: str
    device: str | None
    md: str | None
    fstype: str | None
    size_kib: int | None
    used_kib: int | None
    avail_kib: int | None

    @property
    def key(self) -> str:
        return slugify_key(self.mount)

    @property
    def name(self) -> str:
        return self.mount.rstrip("/").rsplit("/", 1)[-1] or self.mount

    @property
    def used_pct(self) -> float | None:
        # wie df: belegt / (belegt + frei); reservierte Bloecke zaehlen nicht
        if self.used_kib is None or self.avail_kib is None or self.used_kib + self.avail_kib <= 0:
            return None
        return round(self.used_kib * 100.0 / (self.used_kib + self.avail_kib), 1)


@dataclass(frozen=True, slots=True)
class Smart:
    """Eigene Grundwerte einer Platte (smartctl auf der NAS, nur wenn sie ohnehin aktiv war)."""

    state: str | None
    checked_uptime_s: int | None
    health: str | None
    temperature: int | None
    power_on_hours: int | None
    power_cycle_count: int | None
    reallocated_sector_count: int | None
    current_pending_sector_count: int | None
    reported_uncorrectable_errors: int | None
    model: str | None
    smr: bool | None

    @property
    def failed(self) -> bool:
        return self.health == "failed"

    @property
    def warnings(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for key in ("reallocated_sector_count", "current_pending_sector_count", "reported_uncorrectable_errors"):
            value = getattr(self, key)
            if value:
                out[key] = value
        return out


@dataclass(frozen=True, slots=True)
class Disk:
    """Eine Platte der Arrays oder Volumes."""

    name: str
    model: str | None
    serial_hash: str | None
    serial_tail: str | None
    reads: int | None
    writes: int | None
    last_io_uptime_s: int | None
    smart: Smart | None


@dataclass(frozen=True, slots=True)
class Agent:
    """SMART-Sniffer-Agent auf der NAS (optionaler Autostart der App)."""

    autostart: bool
    running: bool | None


@dataclass(frozen=True, slots=True)
class NasStatus:
    """Inhalt von status.json."""

    schema: int
    app_name: str | None
    app_version: str | None
    id: str | None
    model: str | None
    generated_at: int | None
    uptime_s: int | None
    interval_s: int
    smart_source: str
    agent: Agent
    arrays: tuple[Array, ...]
    volumes: tuple[Volume, ...]
    disks: tuple[Disk, ...]

    def array(self, name: str) -> Array | None:
        return next((a for a in self.arrays if a.name == name), None)

    def volume(self, key: str) -> Volume | None:
        return next((v for v in self.volumes if v.key == key), None)

    def disk(self, name: str) -> Disk | None:
        return next((d for d in self.disks if d.name == name), None)

    @property
    def data_arrays(self) -> list[Array]:
        return [a for a in self.arrays if a.role == "data"]


def _parse_member(raw: Any) -> Member | None:
    if not isinstance(raw, dict):
        return None
    return Member(
        dev=_str(raw.get("dev")),
        disk=_str(raw.get("disk")),
        desc_nr=_int(raw.get("desc_nr")),
        flags=_str(raw.get("flags")),
        state=_str(raw.get("state")),
        slot=_str(raw.get("slot")),
        errors=_int(raw.get("errors")),
        recovery_start=_str(raw.get("recovery_start")),
        bad_blocks=_int(raw.get("bad_blocks")),
        unacked_bad_blocks=_int(raw.get("unacked_bad_blocks")),
    )


def _parse_array(raw: Any) -> Array | None:
    if not isinstance(raw, dict):
        return None
    name = _str(raw.get("name"))
    if not name or not re.fullmatch(r"md[a-z0-9_]*", name):
        return None
    status = raw.get("status")
    if status not in ARRAY_STATUSES or status == "missing":
        status = "unknown"
    members_raw = raw.get("members")
    members = tuple(m for m in (_parse_member(x) for x in members_raw) if m) if isinstance(members_raw, list) else ()
    return Array(
        name=name,
        level=_str(raw.get("level")),
        role=_choice(raw.get("role"), ARRAY_ROLES) or "system",
        mount=_str(raw.get("mount")),
        fstype=_str(raw.get("fstype")),
        array_state=_str(raw.get("array_state")),
        read_only=_bool(raw.get("read_only")),
        redundant=_bool(raw.get("redundant")),
        raid_disks=_int(raw.get("raid_disks")),
        degraded=_int(raw.get("degraded")),
        mdstat_status=_str(raw.get("mdstat_status")),
        size_kib=_int(raw.get("size_kib")),
        sync_action=_choice(raw.get("sync_action"), SYNC_ACTIONS),
        last_sync_action=_str(raw.get("last_sync_action")),
        sync_completed=_str(raw.get("sync_completed")),
        sync_speed_kib_s=_int(raw.get("sync_speed_kib_s")),
        delayed=raw.get("delayed") is True,
        pending=raw.get("pending") is True,
        progress_label=_str(raw.get("progress_label")),
        progress_pct=_num(raw.get("progress_pct")),
        progress_done_kib=_int(raw.get("progress_done_kib")),
        progress_total_kib=_int(raw.get("progress_total_kib")),
        progress_source=_str(raw.get("progress_source")),
        speed_kib_s=_int(raw.get("speed_kib_s")),
        eta_s=_int(raw.get("eta_s")),
        mismatch_cnt=_int(raw.get("mismatch_cnt")),
        status=status,
        members=members,
    )


def _parse_volume(raw: Any) -> Volume | None:
    if not isinstance(raw, dict):
        return None
    mount = _str(raw.get("mount"))
    if not mount or mount == "?":
        return None
    return Volume(
        mount=mount,
        device=_str(raw.get("device")),
        md=_str(raw.get("md")),
        fstype=_str(raw.get("fstype")),
        size_kib=_int(raw.get("size_kib")),
        used_kib=_int(raw.get("used_kib")),
        avail_kib=_int(raw.get("avail_kib")),
    )


def _parse_smart(raw: Any) -> Smart | None:
    if not isinstance(raw, dict):
        return None
    return Smart(
        state=_str(raw.get("state")),
        checked_uptime_s=_int(raw.get("checked_uptime_s")),
        health=_choice(raw.get("health"), ["passed", "failed"]),
        temperature=_int(raw.get("temperature")),
        power_on_hours=_int(raw.get("power_on_hours")),
        power_cycle_count=_int(raw.get("power_cycle_count")),
        reallocated_sector_count=_int(raw.get("reallocated_sector_count")),
        current_pending_sector_count=_int(raw.get("current_pending_sector_count")),
        reported_uncorrectable_errors=_int(raw.get("reported_uncorrectable_errors")),
        model=_str(raw.get("model")),
        smr=_bool(raw.get("smr")),
    )


def _parse_disk(raw: Any) -> Disk | None:
    if not isinstance(raw, dict):
        return None
    name = _str(raw.get("name"))
    if not name or not re.fullmatch(r"[a-z]{2,8}", name):
        return None
    serial = raw.get("serial_hash")
    tail = raw.get("serial_tail")
    return Disk(
        name=name,
        model=_str(raw.get("model")),
        serial_hash=serial if isinstance(serial, str) and re.fullmatch(r"[0-9a-f]{16}", serial) else None,
        serial_tail=tail.upper() if isinstance(tail, str) and re.fullmatch(r"[A-Za-z0-9]{4}", tail) else None,
        reads=_int(raw.get("reads")),
        writes=_int(raw.get("writes")),
        last_io_uptime_s=_int(raw.get("last_io_uptime_s")),
        smart=_parse_smart(raw.get("smart")),
    )


def _norm(text: str | None) -> str:
    return " ".join((text or "").split()).upper()


def _models_match(ours: str | None, theirs: str | None) -> bool:
    """sysfs kuerzt das Modell auf 16 Zeichen ("WDC WD40EFAX-68J"), SMART Sniffer liefert es voll."""
    a, b = _norm(ours), _norm(theirs)
    if not a or not b:
        return True
    return a.startswith(b) or b.startswith(a)


def match_smart_sniffer(disks: tuple[Disk, ...] | list[Disk], devices: list[tuple[str, str, str | None]]) -> dict[str, str]:
    """NAS-Platten den Geraeten von SMART Sniffer zuordnen: Plattenname -> device_id.

    devices: (device_id, Seriennummer, Modell) aus dem Geraeteregister.
    1. ueber den Hash der Seriennummer (eindeutig), 2. ueber die letzten 4 Zeichen plus Modell,
    nur wenn genau ein Geraet passt und kein anderes eigenes Laufwerk dieselben 4 Zeichen hat.
    """
    by_hash: dict[str, str] = {}
    for device_id, serial, _model in devices:
        if serial:
            by_hash.setdefault(serial_hash(serial), device_id)
    result: dict[str, str] = {}
    used: set[str] = set()
    for disk in disks:
        if disk.serial_hash and disk.serial_hash in by_hash and by_hash[disk.serial_hash] not in used:
            result[disk.name] = by_hash[disk.serial_hash]
            used.add(result[disk.name])
    tails = [d.serial_tail for d in disks if d.serial_tail]
    for disk in disks:
        if disk.name in result or not disk.serial_tail or tails.count(disk.serial_tail) != 1:
            continue
        candidates = [
            device_id
            for device_id, serial, model in devices
            if device_id not in used and _norm(serial).endswith(disk.serial_tail) and _models_match(disk.model, model)
        ]
        if len(candidates) == 1:
            result[disk.name] = candidates[0]
            used.add(candidates[0])
    return result


def parse_status(raw: Any) -> NasStatus:
    """status.json (bereits als Python-Objekt) pruefen und in das Datenmodell uebernehmen."""
    if not isinstance(raw, dict):
        raise InvalidStatusError("status.json ist kein JSON-Objekt")
    schema = raw.get("schema")
    if isinstance(schema, bool) or not isinstance(schema, int):
        raise InvalidStatusError("Feld 'schema' fehlt")
    for key in ("arrays", "volumes"):
        if key in raw and not isinstance(raw[key], list):
            raise InvalidStatusError(f"Feld '{key}' ist keine Liste")
    app = raw.get("app") if isinstance(raw.get("app"), dict) else {}
    agent_raw = raw.get("agent") if isinstance(raw.get("agent"), dict) else {}
    ident = raw.get("id")
    if not (isinstance(ident, str) and re.fullmatch(r"[0-9a-f-]{36}", ident)):
        ident = None
    interval = _int(raw.get("interval_s"))
    arrays: list[Array] = []
    seen: set[str] = set()
    for item in raw.get("arrays") or []:
        array = _parse_array(item)
        if array and array.name not in seen:
            seen.add(array.name)
            arrays.append(array)
    volumes: list[Volume] = []
    seen_v: set[str] = set()
    for item in raw.get("volumes") or []:
        volume = _parse_volume(item)
        if volume and volume.key not in seen_v:
            seen_v.add(volume.key)
            volumes.append(volume)
    disks: list[Disk] = []
    seen_d: set[str] = set()
    for item in raw.get("disks") or [] if isinstance(raw.get("disks"), list) else []:
        disk = _parse_disk(item)
        if disk and disk.name not in seen_d:
            seen_d.add(disk.name)
            disks.append(disk)
    return NasStatus(
        schema=schema,
        app_name=_str(app.get("name")),
        app_version=_str(app.get("version")),
        id=ident,
        model=_str(raw.get("model")),
        generated_at=_int(raw.get("generated_at")),
        uptime_s=_int(raw.get("uptime_s")),
        interval_s=interval if interval and 10 <= interval <= 3600 else 300,
        smart_source=_choice(raw.get("smart_source"), ["app", "off"]) or "off",
        agent=Agent(autostart=agent_raw.get("autostart") is True, running=_bool(agent_raw.get("running"))),
        arrays=tuple(arrays),
        volumes=tuple(volumes),
        disks=tuple(disks),
    )


def resolve_seen_at(
    *,
    now: datetime,
    key: tuple[int | None, int | None],
    uptime_s: int | None,
    interval_s: int,
    last_key: tuple[int | None, int | None] | None,
    last_seen_at: datetime | None,
    previous_uptime_s: int | None,
    restored: bool,
    grace_s: int = STALE_GRACE_S,
) -> datetime:
    """Zeitpunkt bestimmen, zu dem HA diesen Stand der NAS zuerst gesehen hat.

    Nach einem HA-Neustart gilt fuer eine unveraenderte status.json weiter der gesicherte Zeitpunkt;
    kam waehrend des Neustarts ein neuer Stand derselben NAS-Laufzeit, wird er ueber uptime_s verankert,
    solange das plausibel vor 'now' liegt (ohne sich auf die NAS-Uhr zu verlassen).
    """
    if key == last_key and last_seen_at is not None and last_seen_at <= now:
        return last_seen_at
    if (
        restored
        and last_seen_at is not None
        and previous_uptime_s is not None
        and uptime_s is not None
        and uptime_s > previous_uptime_s
    ):
        estimated = last_seen_at + timedelta(seconds=uptime_s - previous_uptime_s)
        lag = (now - estimated).total_seconds()
        if 0 <= lag <= interval_s + grace_s:
            return estimated
    return now

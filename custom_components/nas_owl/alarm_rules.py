"""Alarmregeln von NAS Owl: welche NAS-Zustaende einen Alarm ausloesen, und die Texte dazu.

Ohne Home Assistant nutzbar und testbar. Die Ausloesung (Benachrichtigung, Event, Push) macht alarms.py.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .const import DISK_SOURCE_APP, FAILURE_STATUSES, REBUILD_STATUSES, SEVERITIES
from .model import NasStatus

# Alarmarten und wie viele Abrufe in Folge der Zustand bestehen muss, bevor gemeldet wird
DEBOUNCE: dict[str, int] = {
    "raid_failure": 1,
    "raid_rebuild": 1,
    "member_fault": 1,
    "member_errors": 1,
    "mismatch": 1,
    "volume_full": 2,
    "disk_smart_failed": 1,
    "disk_smart_warning": 1,
    "disk_temperature": 2,
    "agent_down": 2,
    "app_unreachable": 1,
}


@dataclass(frozen=True, slots=True)
class Alarm:
    """Ein aktiver Alarm. `key` ist je Ursache eindeutig (z. B. 'raid_failure:md1')."""

    key: str
    kind: str
    severity: str
    subject: str
    data: dict[str, Any] = field(default_factory=dict, compare=False, hash=False)

    def as_dict(self) -> dict[str, Any]:
        return {"key": self.key, "kind": self.kind, "severity": self.severity, "subject": self.subject, **self.data}


def severity_rank(severity: str) -> int:
    return SEVERITIES.index(severity) if severity in SEVERITIES else 0


def evaluate(
    status: NasStatus,
    *,
    known_arrays: set[str] | frozenset[str] = frozenset(),
    disk_source: str = DISK_SOURCE_APP,
    volume_full_pct: int = 90,
    disk_temp_max: int = 55,
) -> dict[str, Alarm]:
    """Alle Alarmbedingungen aus einem status.json (ohne Erreichbarkeit, die prueft alarms.py)."""
    out: dict[str, Alarm] = {}

    def add(kind: str, subject: str, severity: str, **data: Any) -> None:
        key = f"{kind}:{subject}" if subject else kind
        out[key] = Alarm(key=key, kind=kind, severity=severity, subject=subject, data=data)

    present = {a.name for a in status.arrays}
    for name in sorted(set(known_arrays) - present):
        add("raid_failure", name, "critical", array=name, status="missing")

    for array in status.arrays:
        if array.status in FAILURE_STATUSES:
            add(
                "raid_failure",
                array.name,
                "critical",
                array=array.name,
                status=array.status,
                role=array.role,
                mdstat_status=array.mdstat_status,
                degraded=array.degraded,
            )
        elif array.status in REBUILD_STATUSES:
            add(
                "raid_rebuild",
                array.name,
                "warning",
                array=array.name,
                status=array.status,
                role=array.role,
                progress=array.progress,
                remaining_s=array.remaining_s,
            )
        elif array.status == "unknown":
            add("raid_failure", array.name, "warning", array=array.name, status="unknown", role=array.role)
        for member in array.members:
            if member.faulty:
                add(
                    "member_fault",
                    f"{array.name}/{member.dev}",
                    "critical",
                    array=array.name,
                    dev=member.dev,
                    disk=member.disk,
                    member_state=member.state,
                )
            elif member.has_errors:
                add(
                    "member_errors",
                    f"{array.name}/{member.dev}",
                    "warning",
                    array=array.name,
                    dev=member.dev,
                    disk=member.disk,
                    errors=member.errors or 0,
                    bad_blocks=(member.bad_blocks or 0) + (member.unacked_bad_blocks or 0),
                )
        # Abweichungen nach einer Pruefung: nur fuer Datenarrays, nur im Leerlauf nach check/repair
        if (
            array.role == "data"
            and array.mismatch_cnt
            and array.sync_action == "idle"
            and array.last_sync_action in ("check", "repair")
        ):
            add("mismatch", array.name, "warning", array=array.name, mismatch_cnt=array.mismatch_cnt)

    for volume in status.volumes:
        pct = volume.used_pct
        if pct is not None and pct >= volume_full_pct:
            add(
                "volume_full",
                volume.key,
                "critical" if pct >= max(volume_full_pct, 98) else "warning",
                volume=volume.name,
                mount=volume.mount,
                used_pct=pct,
                threshold=volume_full_pct,
                avail_kib=volume.avail_kib,
            )

    if disk_source == DISK_SOURCE_APP:
        for disk in status.disks:
            smart = disk.smart
            if smart is None:
                continue
            if smart.failed:
                add("disk_smart_failed", disk.name, "critical", disk=disk.name, model=smart.model or disk.model)
            elif smart.warnings:
                add("disk_smart_warning", disk.name, "warning", disk=disk.name, model=smart.model or disk.model, **smart.warnings)
            if smart.temperature is not None and smart.temperature >= disk_temp_max:
                add("disk_temperature", disk.name, "warning", disk=disk.name, temperature=smart.temperature, threshold=disk_temp_max)

    if status.agent.autostart and status.agent.running is False:
        add("agent_down", "", "warning")

    return out


# ---------------------------------------------------------------------------------------------
# Texte (de/en). Bewusst hier und nicht in translations/*.json: Benachrichtigungen und Push sind
# freier Text mit Werten; die Sprache folgt der Sprache von Home Assistant.

_STATUS_TEXT = {
    "de": {
        "degraded": "beeinträchtigt (eine Platte fehlt oder ist ausgefallen)",
        "inactive": "inaktiv (nicht zusammengesetzt)",
        "failed": "ausgefallen",
        "missing": "fehlt (nicht mehr gemeldet)",
        "unknown": "unbekannt",
        "rebuilding": "Wiederaufbau läuft",
        "rebuild_delayed": "Wiederaufbau wartet auf ein anderes Array",
    },
    "en": {
        "degraded": "degraded (a disk is missing or failed)",
        "inactive": "inactive (not assembled)",
        "failed": "failed",
        "missing": "missing (no longer reported)",
        "unknown": "unknown",
        "rebuilding": "rebuild running",
        "rebuild_delayed": "rebuild waiting for another array",
    },
}


def _fmt_duration(seconds: int | None, lang: str) -> str:
    if seconds is None:
        return "?"
    minutes = max(0, int(seconds) // 60)
    hours, minutes = divmod(minutes, 60)
    if lang == "de":
        return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def _fmt_size_kib(kib: int | None) -> str:
    if kib is None:
        return "?"
    gib = kib / 1024 / 1024
    if gib >= 1024:
        return f"{gib / 1024:.2f} TiB"
    return f"{gib:.1f} GiB"


def render(alarm: Alarm, *, lang: str, nas: str, resolved: bool = False) -> tuple[str, str]:
    """Titel und Text einer Benachrichtigung."""
    de = lang.split("-")[0].lower() == "de"
    lg = "de" if de else "en"
    d = alarm.data
    status_txt = _STATUS_TEXT[lg].get(str(d.get("status")), str(d.get("status")))
    k = alarm.kind
    if resolved:
        titles_de = {
            "raid_failure": f"{nas}: RAID {d.get('array')} wieder in Ordnung",
            "raid_rebuild": f"{nas}: Wiederaufbau von {d.get('array')} beendet",
            "member_fault": f"{nas}: Plattenfehler in {d.get('array')} behoben",
            "member_errors": f"{nas}: Fehlerzähler {d.get('dev')} zurückgesetzt",
            "mismatch": f"{nas}: Abweichungen in {d.get('array')} behoben",
            "volume_full": f"{nas}: {d.get('volume')} wieder unter {d.get('threshold')} %",
            "disk_smart_failed": f"{nas}: SMART {d.get('disk')} wieder OK",
            "disk_smart_warning": f"{nas}: SMART-Warnung {d.get('disk')} erledigt",
            "disk_temperature": f"{nas}: Temperatur {d.get('disk')} wieder normal",
            "agent_down": f"{nas}: SMART-Sniffer-Agent läuft wieder",
            "app_unreachable": f"{nas}: NAS-App wieder erreichbar",
        }
        titles_en = {
            "raid_failure": f"{nas}: RAID {d.get('array')} OK again",
            "raid_rebuild": f"{nas}: rebuild of {d.get('array')} finished",
            "member_fault": f"{nas}: disk fault in {d.get('array')} cleared",
            "member_errors": f"{nas}: error counters of {d.get('dev')} cleared",
            "mismatch": f"{nas}: mismatches in {d.get('array')} cleared",
            "volume_full": f"{nas}: {d.get('volume')} below {d.get('threshold')} % again",
            "disk_smart_failed": f"{nas}: SMART {d.get('disk')} OK again",
            "disk_smart_warning": f"{nas}: SMART warning {d.get('disk')} cleared",
            "disk_temperature": f"{nas}: temperature {d.get('disk')} normal again",
            "agent_down": f"{nas}: SMART Sniffer agent running again",
            "app_unreachable": f"{nas}: NAS app reachable again",
        }
        title = (titles_de if de else titles_en).get(k, nas)
        if k == "raid_rebuild":
            msg = "Bitte den Zustand des Arrays prüfen." if de else "Please check the array state."
        else:
            msg = "Der Zustand ist behoben." if de else "The condition has cleared."
        return title, msg

    if k == "raid_failure":
        title = f"{nas}: RAID {d.get('array')} {status_txt}"
        if de:
            msg = (
                f"Das Array {d.get('array')} ({d.get('role', '?')}) ist {status_txt}."
                + (f" Platten: [{d['mdstat_status']}]." if d.get("mdstat_status") else "")
                + " Daten sind jetzt nicht mehr doppelt vorhanden. Defekte Platte im WD-Dashboard prüfen und ersetzen,"
                " vorher sichern."
            )
        else:
            msg = (
                f"Array {d.get('array')} ({d.get('role', '?')}) is {status_txt}."
                + (f" Disks: [{d['mdstat_status']}]." if d.get("mdstat_status") else "")
                + " Data is no longer redundant. Check and replace the failed disk in the WD dashboard, back up first."
            )
    elif k == "raid_rebuild":
        title = f"{nas}: RAID {d.get('array')} {status_txt}"
        prog = d.get("progress")
        if de:
            msg = f"Wiederaufbau von {d.get('array')}" + (
                f": {prog:.1f} %, Restzeit ca. {_fmt_duration(d.get('remaining_s'), lg)}." if prog is not None else " wartet."
            ) + " Bis zum Ende ist das Array nicht ausfallsicher. NAS nicht ausschalten."
        else:
            msg = f"Rebuild of {d.get('array')}" + (
                f": {prog:.1f} %, about {_fmt_duration(d.get('remaining_s'), lg)} left." if prog is not None else " is waiting."
            ) + " The array is not redundant until it finishes. Do not power off the NAS."
    elif k == "member_fault":
        title = f"{nas}: Platte {d.get('disk') or d.get('dev')} defekt" if de else f"{nas}: disk {d.get('disk') or d.get('dev')} failed"
        msg = (
            f"{d.get('dev')} in {d.get('array')} meldet „{d.get('member_state')}“. Platte prüfen und ersetzen."
            if de
            else f"{d.get('dev')} in {d.get('array')} reports '{d.get('member_state')}'. Check and replace the disk."
        )
    elif k == "member_errors":
        title = f"{nas}: Lesefehler auf {d.get('dev')}" if de else f"{nas}: read errors on {d.get('dev')}"
        msg = (
            f"{d.get('dev')} in {d.get('array')}: {d.get('errors')} korrigierte Lesefehler, {d.get('bad_blocks')} fehlerhafte Blöcke."
            " Platte beobachten (SMART)."
            if de
            else f"{d.get('dev')} in {d.get('array')}: {d.get('errors')} corrected read errors, {d.get('bad_blocks')} bad blocks."
            " Watch the disk (SMART)."
        )
    elif k == "mismatch":
        title = f"{nas}: Abweichungen in {d.get('array')}" if de else f"{nas}: mismatches in {d.get('array')}"
        msg = (
            f"Die letzte Prüfung fand {d.get('mismatch_cnt')} abweichende Sektoren. Bei RAID 1 oft harmlos, sonst eine Reparatur starten."
            if de
            else f"The last check found {d.get('mismatch_cnt')} mismatched sectors. Often harmless on RAID 1, otherwise run a repair."
        )
    elif k == "volume_full":
        title = f"{nas}: {d.get('volume')} zu {d.get('used_pct')} % belegt" if de else f"{nas}: {d.get('volume')} {d.get('used_pct')} % full"
        msg = (
            f"Volume {d.get('mount')}: noch {_fmt_size_kib(d.get('avail_kib'))} frei (Schwelle {d.get('threshold')} %)."
            if de
            else f"Volume {d.get('mount')}: {_fmt_size_kib(d.get('avail_kib'))} free (threshold {d.get('threshold')} %)."
        )
    elif k == "disk_smart_failed":
        title = f"{nas}: SMART meldet Ausfall von {d.get('disk')}" if de else f"{nas}: SMART reports {d.get('disk')} failing"
        msg = (
            f"{d.get('model') or d.get('disk')}: SMART-Selbsttest FAILED. Sofort sichern und die Platte ersetzen."
            if de
            else f"{d.get('model') or d.get('disk')}: SMART self-assessment FAILED. Back up now and replace the disk."
        )
    elif k == "disk_smart_warning":
        parts = []
        for key, label_de, label_en in (
            ("reallocated_sector_count", "umgelagerte Sektoren", "reallocated sectors"),
            ("current_pending_sector_count", "schwebende Sektoren", "pending sectors"),
            ("reported_uncorrectable_errors", "nicht korrigierbare Fehler", "uncorrectable errors"),
        ):
            if d.get(key):
                parts.append(f"{d[key]} {label_de if de else label_en}")
        title = f"{nas}: SMART-Warnung {d.get('disk')}" if de else f"{nas}: SMART warning {d.get('disk')}"
        msg = (f"{d.get('model') or d.get('disk')}: " + ", ".join(parts) + (". Platte beobachten." if de else ". Watch the disk."))
    elif k == "disk_temperature":
        title = f"{nas}: {d.get('disk')} {d.get('temperature')} °C" if de else f"{nas}: {d.get('disk')} at {d.get('temperature')} °C"
        msg = (
            f"Die Platte ist wärmer als {d.get('threshold')} °C. Lüftung und Aufstellort prüfen."
            if de
            else f"The disk is hotter than {d.get('threshold')} °C. Check ventilation."
        )
    elif k == "agent_down":
        title = f"{nas}: SMART-Sniffer-Agent läuft nicht" if de else f"{nas}: SMART Sniffer agent not running"
        msg = (
            "Die NAS-App sollte den Agenten starten, er läuft aber nicht. Im WD-Dashboard die App NAS Owl aus- und"
            " wieder einschalten; Ausgabe des Agenten: /tmp/nas_owl.d/agent.log auf der NAS."
            if de
            else "The NAS app should start the agent, but it is not running. Switch the NAS Owl app off and on in the"
            " WD dashboard; agent output: /tmp/nas_owl.d/agent.log on the NAS."
        )
    elif k == "app_unreachable":
        title = f"{nas}: NAS-App nicht erreichbar" if de else f"{nas}: NAS app unreachable"
        mins = d.get("minutes")
        msg = (
            f"Seit {mins} Minuten keine Daten von der NAS ({d.get('reason')}). NAS aus, App aus, Datenvolume nicht"
            " eingehängt oder Netzwerkproblem. RAID-Zustand ist unbekannt."
            if de
            else f"No data from the NAS for {mins} minutes ({d.get('reason')}). NAS off, app off, data volume not"
            " mounted, or a network problem. RAID state is unknown."
        )
    elif k == "nas_restart":
        title = f"{nas}: NAS neu gestartet" if de else f"{nas}: NAS restarted"
        msg = (
            f"Die NAS läuft seit {_fmt_duration(d.get('uptime_s'), lg)} (Neustart erkannt)."
            if de
            else f"The NAS has been up for {_fmt_duration(d.get('uptime_s'), lg)} (restart detected)."
        )
    else:
        title, msg = nas, alarm.kind
    return title, msg

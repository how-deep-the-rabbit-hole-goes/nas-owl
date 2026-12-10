"""NAS-Alarme von NAS Owl: Event, HA-Benachrichtigung und optional Push ueber Notify-Dienste oder Skripte.

Ausgeloest wird nur beim Wechsel (neuer Alarm, Alarm behoben), nie bei jedem Abruf. Aktive Alarme ueberstehen
einen Neustart von Home Assistant (gespeichert in .storage), damit kein Push doppelt kommt.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .alarm_rules import DEBOUNCE, Alarm, evaluate, render, severity_rank
from .const import (
    CONF_DISK_SOURCE,
    CONF_DISK_TEMP_MAX,
    CONF_NOTIFY_MIN_SEVERITY,
    CONF_NOTIFY_PERSISTENT,
    CONF_NOTIFY_TARGETS,
    CONF_UNREACHABLE_MIN,
    CONF_VOLUME_FULL_PCT,
    DEFAULT_DISK_TEMP_MAX,
    DEFAULT_NOTIFY_MIN_SEVERITY,
    DEFAULT_NOTIFY_PERSISTENT,
    DEFAULT_NOTIFY_TARGETS,
    DEFAULT_UNREACHABLE_MIN,
    DEFAULT_VOLUME_FULL_PCT,
    DISK_SOURCE_APP,
    DOMAIN,
    EVENT_ALARM,
    SEVERITIES,
)
from .coordinator import NasOwlConfigEntry, NasOwlCoordinator

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1


def parse_targets(text: str | None) -> list[str]:
    """'notify.mobile_app_x, script.y' -> ['notify.mobile_app_x', 'script.y'] (Leerzeichen, Komma, Zeilen)."""
    if not text:
        return []
    out: list[str] = []
    for part in text.replace("\n", ",").replace(";", ",").split(","):
        part = part.strip()
        if part and part not in out:
            out.append(part)
    return out


def invalid_targets(hass: HomeAssistant, targets: list[str]) -> list[str]:
    """Ziele, die es nicht gibt (notify.<dienst> oder script.<skript>)."""
    bad: list[str] = []
    for target in targets:
        domain, _, name = target.partition(".")
        if domain not in ("notify", "script") or not name or not hass.services.has_service(domain, name):
            bad.append(target)
    return bad


class AlarmManager:
    """Verwaltet die aktiven Alarme eines Konfigurationseintrags."""

    def __init__(self, hass: HomeAssistant, entry: NasOwlConfigEntry, coordinator: NasOwlCoordinator) -> None:
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self.active: dict[str, dict[str, Any]] = {}
        self._pending: dict[str, int] = {}
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.alarms.{entry.entry_id}")
        self._restart_seen: datetime | None = None

    # ---------- Einstellungen ----------

    def _opt(self, key: str, default: Any) -> Any:
        return self.entry.options.get(key, default)

    @property
    def min_severity(self) -> str:
        value = self._opt(CONF_NOTIFY_MIN_SEVERITY, DEFAULT_NOTIFY_MIN_SEVERITY)
        return value if value in SEVERITIES else DEFAULT_NOTIFY_MIN_SEVERITY

    @property
    def lang(self) -> str:
        return "de" if (self.hass.config.language or "en").lower().startswith("de") else "en"

    @property
    def nas_name(self) -> str:
        return self.entry.title

    # ---------- Lebenszyklus ----------

    async def async_setup(self) -> None:
        stored = await self._store.async_load()
        if isinstance(stored, dict) and isinstance(stored.get("active"), dict):
            for key, item in stored["active"].items():
                if isinstance(item, dict) and item.get("kind") and item.get("severity") in SEVERITIES:
                    self.active[key] = item
        # HA-Benachrichtigungen ueberstehen keinen Neustart: fuer weiter aktive Alarme neu anlegen (ohne Push)
        for key, item in self.active.items():
            self._persistent(key, item, resolved=False)
        self._unsubs.append(self.coordinator.async_add_listener(self._on_coordinator))
        self._unsubs.append(async_track_time_interval(self.hass, self._on_tick, timedelta(minutes=1)))
        self._on_coordinator()

    async def async_unload(self) -> None:
        """Beim Entladen sofort speichern (sonst kaeme nach einem Neuladen derselbe Push noch einmal)."""
        while self._unsubs:
            self._unsubs.pop()()
        await self._store.async_save({"active": self.active})

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    def as_list(self) -> list[dict[str, Any]]:
        out = []
        for key, item in sorted(self.active.items(), key=lambda kv: (-severity_rank(kv[1]["severity"]), kv[0])):
            alarm = Alarm(key=key, kind=item["kind"], severity=item["severity"], subject=item.get("subject", ""), data=item.get("data", {}))
            title, message = render(alarm, lang=self.lang, nas=self.nas_name)
            out.append({"key": key, "kind": item["kind"], "severity": item["severity"], "since": item.get("since"), "title": title, "message": message})
        return out

    # ---------- Auswertung ----------

    @callback
    def _on_coordinator(self) -> None:
        coordinator = self.coordinator
        if coordinator.last_update_success and coordinator.data:
            found = evaluate(
                coordinator.data.status,
                known_arrays=coordinator.known_arrays,
                disk_source=self._opt(CONF_DISK_SOURCE, DISK_SOURCE_APP),
                volume_full_pct=self._opt(CONF_VOLUME_FULL_PCT, DEFAULT_VOLUME_FULL_PCT),
                disk_temp_max=self._opt(CONF_DISK_TEMP_MAX, DEFAULT_DISK_TEMP_MAX),
            )
            self._apply(found)
            restart = coordinator.restart_detected_at
            if restart is not None and restart != self._restart_seen:
                self._restart_seen = restart
                alarm = Alarm(key="nas_restart", kind="nas_restart", severity="info", subject="", data={"uptime_s": coordinator.data.status.uptime_s})
                self._announce(alarm.key, self._item(alarm), "on", push=True)
        self._on_tick()

    @callback
    def _on_tick(self, _now: datetime | None = None) -> None:
        coordinator = self.coordinator
        key = "app_unreachable"
        since = coordinator.failing_since
        if not coordinator.last_update_success and since is not None:
            minutes = int((dt_util.utcnow() - since).total_seconds() // 60)
            limit = int(self._opt(CONF_UNREACHABLE_MIN, DEFAULT_UNREACHABLE_MIN))
            if minutes >= limit and key not in self.active:
                alarm = Alarm(
                    key=key,
                    kind=key,
                    severity="critical",
                    subject="",
                    data={"minutes": minutes, "reason": coordinator.last_error or "?"},
                )
                self._raise(alarm)
        elif coordinator.last_update_success and key in self.active:
            self._clear(key)

    @callback
    def _apply(self, found: dict[str, Alarm]) -> None:
        for key, alarm in found.items():
            count = self._pending.get(key, 0) + 1
            self._pending[key] = count
            if key in self.active:
                self._update(alarm)
            elif count >= DEBOUNCE.get(alarm.kind, 1):
                self._raise(alarm)
        for key in list(self._pending):
            if key not in found:
                del self._pending[key]
        for key in list(self.active):
            if key not in found and self.active[key]["kind"] != "app_unreachable":
                self._clear(key)

    # ---------- Ausloesen ----------

    def _item(self, alarm: Alarm) -> dict[str, Any]:
        return {
            "kind": alarm.kind,
            "severity": alarm.severity,
            "subject": alarm.subject,
            "since": dt_util.utcnow().replace(microsecond=0).isoformat(),
            "data": dict(alarm.data),
        }

    @callback
    def _raise(self, alarm: Alarm) -> None:
        item = self._item(alarm)
        self.active[alarm.key] = item
        _LOGGER.info("%s: alarm %s (%s)", self.nas_name, alarm.key, alarm.severity)
        self._announce(alarm.key, item, "on", push=True)
        self._changed()

    @callback
    def _update(self, alarm: Alarm) -> None:
        item = self.active[alarm.key]
        if item.get("data") == alarm.data and item.get("severity") == alarm.severity:
            return
        escalated = severity_rank(alarm.severity) > severity_rank(item["severity"])
        item["data"] = dict(alarm.data)
        item["severity"] = alarm.severity
        if escalated:
            self._announce(alarm.key, item, "on", push=True)
        else:
            # z. B. Fortschritt des Wiederaufbaus: Text der Benachrichtigung auffrischen, ohne Push
            self._persistent(alarm.key, item, resolved=False)
        self._changed()

    @callback
    def _clear(self, key: str) -> None:
        item = self.active.pop(key)
        _LOGGER.info("%s: alarm %s resolved", self.nas_name, key)
        self._announce(key, item, "off", push=True)
        self._changed()

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(lambda: {"active": self.active}, 5)
        for listener in list(self._listeners):
            listener()

    def _notification_id(self, key: str) -> str:
        return f"{DOMAIN}_{self.entry.entry_id}_{key}".replace(":", "_").replace("/", "_")

    @callback
    def _persistent(self, key: str, item: dict[str, Any], *, resolved: bool) -> None:
        if not self._opt(CONF_NOTIFY_PERSISTENT, DEFAULT_NOTIFY_PERSISTENT):
            return
        if severity_rank(item["severity"]) < severity_rank(self.min_severity):
            return
        alarm = Alarm(key=key, kind=item["kind"], severity=item["severity"], subject=item.get("subject", ""), data=item.get("data", {}))
        title, message = render(alarm, lang=self.lang, nas=self.nas_name, resolved=resolved)
        persistent_notification.async_create(self.hass, message, title=title, notification_id=self._notification_id(key))

    @callback
    def _announce(self, key: str, item: dict[str, Any], state: str, *, push: bool) -> None:
        alarm = Alarm(key=key, kind=item["kind"], severity=item["severity"], subject=item.get("subject", ""), data=item.get("data", {}))
        resolved = state == "off"
        title, message = render(alarm, lang=self.lang, nas=self.nas_name, resolved=resolved)
        details = {k: v for k, v in item.get("data", {}).items() if isinstance(v, (str, int, float, bool)) or v is None}
        self.hass.bus.async_fire(
            EVENT_ALARM,
            {
                **details,  # zuerst: die festen Felder unten duerfen nie ueberschrieben werden
                "entry_id": self.entry.entry_id,
                "device_id": self._device_id(),
                "nas": self.nas_name,
                "key": key,
                "alarm": item["kind"],
                "severity": item["severity"],
                "state": state,
                "title": title,
                "message": message,
            },
        )
        self._persistent(key, item, resolved=resolved)
        if push and severity_rank(item["severity"]) >= severity_rank(self.min_severity):
            for target in parse_targets(self._opt(CONF_NOTIFY_TARGETS, DEFAULT_NOTIFY_TARGETS)):
                self.hass.async_create_task(
                    self._async_send(target, title, message, item, state), name=f"{DOMAIN} notify {target}"
                )

    def _device_id(self) -> str | None:
        uid = self.entry.unique_id or self.entry.entry_id
        registry = dr.async_get(self.hass)
        lookup = getattr(registry, "async_get_device_by_identifier", None)
        if lookup is not None:  # ab HA 2026.x; async_get_device ist veraltet
            device = lookup((DOMAIN, uid), self.entry.entry_id)
        else:  # pragma: no cover - aeltere Versionen
            device = registry.async_get_device(identifiers={(DOMAIN, uid)})
        return device.id if device else None

    async def _async_send(self, target: str, title: str, message: str, item: dict[str, Any], state: str) -> None:
        domain, _, name = target.partition(".")
        if domain == "notify":
            data: dict[str, Any] = {"title": title, "message": message}
        elif domain == "script":
            data = {"title": title, "message": message, "severity": item["severity"], "alarm": item["kind"], "state": state, "nas": self.nas_name}
        else:
            _LOGGER.warning("%s: notify target %s is not supported (only notify.* and script.*)", self.nas_name, target)
            return
        try:
            await self.hass.services.async_call(domain, name, data, blocking=True)
        except Exception as err:  # noqa: BLE001 - ein fehlerhaftes Ziel darf die Alarme nicht stoppen
            _LOGGER.warning("%s: notification via %s failed: %s", self.nas_name, target, err)

"""Binaersensoren von NAS Owl: Problem (RAID/Platten), App erreichbar, SMART je Platte, Agent laeuft.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .alarm_rules import evaluate
from .const import (
    CONF_DISK_SOURCE,
    CONF_DISK_TEMP_MAX,
    CONF_VOLUME_FULL_PCT,
    DEFAULT_DISK_TEMP_MAX,
    DEFAULT_VOLUME_FULL_PCT,
    DISK_SOURCE_APP,
)
from .coordinator import NasOwlConfigEntry, NasOwlCoordinator
from .entity import NasOwlEntity
from .model import Disk

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NasOwlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    created: set[str] = set()
    smart_mode = entry.options.get(CONF_DISK_SOURCE, DISK_SOURCE_APP) == DISK_SOURCE_APP

    def discover() -> list[BinarySensorEntity]:
        new: list[BinarySensorEntity] = []
        data = coordinator.data
        if not data:
            return new
        if data.status.agent.autostart and "agent" not in created:
            created.add("agent")
            new.append(NasOwlAgentSensor(coordinator))
        if smart_mode and data.status.smart_source == "app":
            for disk in data.status.disks:
                key = f"disk_{disk.name}_health"
                if key not in created:
                    created.add(key)
                    new.append(NasOwlDiskHealthSensor(coordinator, disk.name))
        return new

    entities: list[BinarySensorEntity] = [NasOwlProblemSensor(coordinator), NasOwlReachableSensor(coordinator)]
    entities.extend(discover())
    async_add_entities(entities)

    @callback
    def _on_update() -> None:
        if new := discover():
            async_add_entities(new)

    entry.async_on_unload(coordinator.async_add_listener(_on_update))


class NasOwlProblemSensor(NasOwlEntity, BinarySensorEntity):
    """EIN, sobald ein RAID beeintraechtigt ist, sich neu aufbaut, fehlt oder eine Platte im Verbund Fehler hat."""

    _attr_translation_key = "problem"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _unrecorded_attributes = frozenset({"problems", "warnings"})

    def __init__(self, coordinator: NasOwlCoordinator) -> None:
        super().__init__(coordinator, "problem")

    def _alarms(self) -> list[dict[str, Any]]:
        status = self.status
        if status is None:
            return []
        options = self.coordinator.config_entry.options
        found = evaluate(
            status,
            known_arrays=self.coordinator.known_arrays,
            disk_source=options.get(CONF_DISK_SOURCE, DISK_SOURCE_APP),
            volume_full_pct=options.get(CONF_VOLUME_FULL_PCT, DEFAULT_VOLUME_FULL_PCT),
            disk_temp_max=options.get(CONF_DISK_TEMP_MAX, DEFAULT_DISK_TEMP_MAX),
        )
        return [a.as_dict() for a in found.values()]

    @property
    def is_on(self) -> bool | None:
        if self.status is None:
            return None
        return any(a["severity"] == "critical" or a["kind"] == "raid_rebuild" for a in self._alarms())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        alarms = self._alarms()
        return {
            "problems": [a["key"] for a in alarms if a["severity"] == "critical" or a["kind"] == "raid_rebuild"],
            "warnings": [a["key"] for a in alarms if a["severity"] != "critical" and a["kind"] != "raid_rebuild"],
        }


class NasOwlReachableSensor(NasOwlEntity, BinarySensorEntity):
    """Liefert die NAS-App aktuelle Daten? Bleibt immer verfuegbar (sonst waere der Ausfall unsichtbar)."""

    _attr_translation_key = "reachable"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: NasOwlCoordinator) -> None:
        super().__init__(coordinator, "reachable")

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        since = self.coordinator.failing_since
        return {
            "last_error": self.coordinator.last_error,
            "failing_since": since.isoformat() if since else None,
            "host": self.coordinator.host,
        }


class NasOwlDiskHealthSensor(NasOwlEntity, BinarySensorEntity):
    """SMART-Gesamtbewertung einer Platte (eigene Grundwerte der NAS-App). EIN = Problem."""

    _attr_translation_key = "disk_health"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: NasOwlCoordinator, name: str) -> None:
        super().__init__(coordinator, f"disk_{name}_health")
        self._disk = name
        self._attr_translation_placeholders = {"disk": name}

    @property
    def _obj(self) -> Disk | None:
        status = self.status
        return status.disk(self._disk) if status else None

    @property
    def available(self) -> bool:
        disk = self._obj
        return super().available and disk is not None and disk.smart is not None and disk.smart.health is not None

    @property
    def is_on(self) -> bool | None:
        disk = self._obj
        if disk is None or disk.smart is None or disk.smart.health is None:
            return None
        return disk.smart.failed or bool(disk.smart.warnings)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        disk = self._obj
        if disk is None or disk.smart is None:
            return {"disk": self._disk}
        return {"disk": self._disk, "health": disk.smart.health, **disk.smart.warnings}


class NasOwlAgentSensor(NasOwlEntity, BinarySensorEntity):
    """Laeuft der SMART-Sniffer-Agent, den die NAS-App automatisch startet?"""

    _attr_translation_key = "agent"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: NasOwlCoordinator) -> None:
        super().__init__(coordinator, "agent")

    @property
    def is_on(self) -> bool | None:
        status = self.status
        return status.agent.running if status else None

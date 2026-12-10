"""Sensoren von NAS Owl: RAID-Arrays, Volumes, Platten, Alarme.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfDataRate,
    UnitOfInformation,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .const import ARRAY_STATUSES, CONF_DISK_SOURCE, DISK_SOURCE_APP, DISK_SOURCE_SMART_SNIFFER, SYNC_ACTIONS
from .coordinator import NasOwlConfigEntry, NasOwlCoordinator, NasOwlData
from .entity import NasOwlEntity
from .model import Array, Disk, Volume
from .smart_sniffer import async_smart_sniffer_map

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ArraySensorDescription(SensorEntityDescription):
    value_fn: Callable[[Array, NasOwlData], StateType | datetime]


@dataclass(frozen=True, kw_only=True)
class VolumeSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Volume], StateType]


@dataclass(frozen=True, kw_only=True)
class DiskSensorDescription(SensorEntityDescription):
    value_fn: Callable[[Disk, NasOwlData], StateType | datetime]
    smart: bool = False


def _finish_at(array: Array, data: NasOwlData) -> datetime | None:
    remaining = array.remaining_s
    if remaining is None:
        return None
    # "Fertig um" = als HA diesen Stand zuerst sah + Restzeit; aendert sich nur mit neuen Daten der NAS
    return (data.seen_at + timedelta(seconds=remaining)).replace(microsecond=0)


def _last_active(disk: Disk, data: NasOwlData) -> datetime | None:
    up = data.status.uptime_s
    if disk.last_io_uptime_s is None or up is None or disk.last_io_uptime_s > up:
        return None
    # Uhr der NAS kann nach dem Booten falsch gehen: Laufzeit-Differenz auf die HA-Zeit umrechnen
    return (data.seen_at - timedelta(seconds=up - disk.last_io_uptime_s)).replace(microsecond=0)


ARRAY_SENSORS: tuple[ArraySensorDescription, ...] = (
    ArraySensorDescription(
        key="status",
        translation_key="array_status",
        device_class=SensorDeviceClass.ENUM,
        options=ARRAY_STATUSES,
        value_fn=lambda a, d: a.status,
    ),
    ArraySensorDescription(
        key="degraded",
        translation_key="array_degraded",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda a, d: a.degraded,
    ),
    ArraySensorDescription(
        key="progress",
        translation_key="array_progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda a, d: a.progress,
    ),
    ArraySensorDescription(
        key="finish",
        translation_key="array_finish",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_finish_at,
    ),
    ArraySensorDescription(
        key="sync_action",
        translation_key="array_sync_action",
        device_class=SensorDeviceClass.ENUM,
        options=SYNC_ACTIONS,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda a, d: a.sync_action,
    ),
    ArraySensorDescription(
        key="speed",
        translation_key="array_speed",
        device_class=SensorDeviceClass.DATA_RATE,
        native_unit_of_measurement=UnitOfDataRate.KIBIBYTES_PER_SECOND,
        suggested_unit_of_measurement=UnitOfDataRate.MEBIBYTES_PER_SECOND,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda a, d: a.speed,
    ),
    ArraySensorDescription(
        key="mismatch",
        translation_key="array_mismatch",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda a, d: a.mismatch_cnt,
    ),
)

VOLUME_SENSORS: tuple[VolumeSensorDescription, ...] = (
    VolumeSensorDescription(
        key="used_pct",
        translation_key="volume_used_pct",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda v: v.used_pct,
    ),
    VolumeSensorDescription(
        key="used",
        translation_key="volume_used",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.KIBIBYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda v: v.used_kib,
    ),
    VolumeSensorDescription(
        key="free",
        translation_key="volume_free",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.KIBIBYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda v: v.avail_kib,
    ),
    VolumeSensorDescription(
        key="size",
        translation_key="volume_size",
        device_class=SensorDeviceClass.DATA_SIZE,
        native_unit_of_measurement=UnitOfInformation.KIBIBYTES,
        suggested_unit_of_measurement=UnitOfInformation.GIBIBYTES,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda v: v.size_kib,
    ),
)

DISK_SENSORS: tuple[DiskSensorDescription, ...] = (
    DiskSensorDescription(
        key="last_active",
        translation_key="disk_last_active",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_last_active,
    ),
    DiskSensorDescription(
        key="reads",
        translation_key="disk_reads",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda k, d: k.reads,
    ),
    DiskSensorDescription(
        key="writes",
        translation_key="disk_writes",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda k, d: k.writes,
    ),
    DiskSensorDescription(
        key="temperature",
        translation_key="disk_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        smart=True,
        value_fn=lambda k, d: k.smart.temperature if k.smart else None,
    ),
    DiskSensorDescription(
        key="power_on_hours",
        translation_key="disk_power_on_hours",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        smart=True,
        value_fn=lambda k, d: k.smart.power_on_hours if k.smart else None,
    ),
    DiskSensorDescription(
        key="reallocated",
        translation_key="disk_reallocated",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        smart=True,
        value_fn=lambda k, d: k.smart.reallocated_sector_count if k.smart else None,
    ),
    DiskSensorDescription(
        key="pending",
        translation_key="disk_pending",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        smart=True,
        value_fn=lambda k, d: k.smart.current_pending_sector_count if k.smart else None,
    ),
    DiskSensorDescription(
        key="uncorrectable",
        translation_key="disk_uncorrectable",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        smart=True,
        value_fn=lambda k, d: k.smart.reported_uncorrectable_errors if k.smart else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NasOwlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen; neue Arrays, Volumes und Platten kommen spaeter automatisch dazu."""
    coordinator = entry.runtime_data
    created: set[str] = set()
    smart_mode = entry.options.get(CONF_DISK_SOURCE, DISK_SOURCE_APP) == DISK_SOURCE_APP

    def discover() -> list[SensorEntity]:
        new: list[SensorEntity] = []
        data = coordinator.data
        arrays = set(coordinator.known_arrays)
        if data:
            arrays |= {a.name for a in data.status.arrays}
        for name in sorted(arrays):
            for desc in ARRAY_SENSORS:
                key = f"array_{name}_{desc.key}"
                if key not in created:
                    created.add(key)
                    new.append(NasOwlArraySensor(coordinator, name, desc))
        if data:
            for volume in data.status.volumes:
                for desc in VOLUME_SENSORS:
                    key = f"volume_{volume.key}_{desc.key}"
                    if key not in created:
                        created.add(key)
                        new.append(NasOwlVolumeSensor(coordinator, volume.key, volume.name, desc))
            own_smart = smart_mode and data.status.smart_source == "app"
            for disk in data.status.disks:
                for desc in DISK_SENSORS:
                    if desc.smart and not own_smart:
                        continue
                    key = f"disk_{disk.name}_{desc.key}"
                    if key not in created:
                        created.add(key)
                        new.append(NasOwlDiskSensor(coordinator, disk.name, desc))
        return new

    entities: list[SensorEntity] = [NasOwlLastUpdateSensor(coordinator), NasOwlAlarmSensor(coordinator)]
    entities.extend(discover())
    async_add_entities(entities)

    @callback
    def _on_update() -> None:
        if new := discover():
            async_add_entities(new)

    entry.async_on_unload(coordinator.async_add_listener(_on_update))


class NasOwlArraySensor(NasOwlEntity, SensorEntity):
    """Ein Wert eines RAID-Arrays (Status, Fortschritt, Fertig um ...)."""

    entity_description: ArraySensorDescription
    _unrecorded_attributes = frozenset({"members", "mdstat_status", "level", "mount", "role", "raid_disks"})

    def __init__(self, coordinator: NasOwlCoordinator, name: str, description: ArraySensorDescription) -> None:
        super().__init__(coordinator, f"array_{name}_{description.key}")
        self.entity_description = description
        self._array = name
        self._attr_translation_placeholders = {"array": name}

    @property
    def _obj(self) -> Array | None:
        status = self.status
        return status.array(self._array) if status else None

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        # Der Status bleibt verfuegbar und zeigt "fehlt", wenn das Array nicht mehr gemeldet wird
        return self.entity_description.key == "status" or self._obj is not None

    @property
    def native_value(self) -> StateType | datetime:
        array = self._obj
        if array is None:
            return "missing" if self.entity_description.key == "status" else None
        return self.entity_description.value_fn(array, self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        array = self._obj
        if self.entity_description.key == "status":
            return array.as_attributes() if array else {"array": self._array}
        return {"array": self._array}


class NasOwlVolumeSensor(NasOwlEntity, SensorEntity):
    """Belegung eines Volumes."""

    entity_description: VolumeSensorDescription

    def __init__(self, coordinator: NasOwlCoordinator, key: str, name: str, description: VolumeSensorDescription) -> None:
        super().__init__(coordinator, f"volume_{key}_{description.key}")
        self.entity_description = description
        self._volume = key
        self._attr_translation_placeholders = {"volume": name}

    @property
    def _obj(self) -> Volume | None:
        status = self.status
        return status.volume(self._volume) if status else None

    @property
    def available(self) -> bool:
        return super().available and self._obj is not None

    @property
    def native_value(self) -> StateType:
        volume = self._obj
        return self.entity_description.value_fn(volume) if volume else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        volume = self._obj
        if volume is None:
            return {"volume": self._volume}
        return {"volume": self._volume, "mount": volume.mount, "md": volume.md}


class NasOwlDiskSensor(NasOwlEntity, SensorEntity):
    """Werte einer Platte: zuletzt aktiv (aus den Zugriffszaehlern) und optional eigene SMART-Grundwerte."""

    entity_description: DiskSensorDescription
    _unrecorded_attributes = frozenset({"model", "serial_hash", "serial_tail", "smart_sniffer_device_id", "arrays", "smr", "smart_checked_uptime_s"})

    def __init__(self, coordinator: NasOwlCoordinator, name: str, description: DiskSensorDescription) -> None:
        super().__init__(coordinator, f"disk_{name}_{description.key}")
        self.entity_description = description
        self._disk = name
        self._attr_translation_placeholders = {"disk": name}

    @property
    def _obj(self) -> Disk | None:
        status = self.status
        return status.disk(self._disk) if status else None

    @property
    def available(self) -> bool:
        return super().available and self._obj is not None

    @property
    def native_value(self) -> StateType | datetime:
        disk = self._obj
        return self.entity_description.value_fn(disk, self.coordinator.data) if disk else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        disk = self._obj
        attrs: dict[str, Any] = {"disk": self._disk}
        if disk is None or self.entity_description.key != "last_active":
            return attrs
        status = self.status
        attrs["model"] = (disk.smart.model if disk.smart and disk.smart.model else disk.model)
        attrs["arrays"] = sorted({a.name for a in status.arrays for m in a.members if m.disk == disk.name}) if status else []
        attrs["serial_hash"] = disk.serial_hash
        if disk.smart:
            attrs["smr"] = disk.smart.smr
            attrs["smart_checked_uptime_s"] = disk.smart.checked_uptime_s
        attrs["serial_tail"] = disk.serial_tail
        if self.coordinator.config_entry.options.get(CONF_DISK_SOURCE) == DISK_SOURCE_SMART_SNIFFER and status:
            attrs["smart_sniffer_device_id"] = async_smart_sniffer_map(self.hass, status.disks).get(disk.name)
        return attrs


class NasOwlLastUpdateSensor(NasOwlEntity, SensorEntity):
    """Zeitpunkt, zu dem HA den aktuellen Stand der NAS zuerst gesehen hat."""

    _attr_translation_key = "last_update"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: NasOwlCoordinator) -> None:
        super().__init__(coordinator, "last_update")

    @property
    def native_value(self) -> datetime | None:
        data = self.coordinator.data
        return data.seen_at.replace(microsecond=0) if data else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        status = self.status
        if status is None:
            return None
        return {
            "interval_s": status.interval_s,
            "uptime_s": status.uptime_s,
            "app_version": status.app_version,
            "smart_source": status.smart_source,
        }


class NasOwlAlarmSensor(NasOwlEntity, SensorEntity):
    """Anzahl der aktiven Alarme; die Liste steht im Attribut 'alarms' (fuer Karte und Automationen)."""

    _attr_translation_key = "alarms"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"alarms"})

    def __init__(self, coordinator: NasOwlCoordinator) -> None:
        super().__init__(coordinator, "alarms")

    @property
    def available(self) -> bool:
        # bleibt verfuegbar: "NAS-App nicht erreichbar" ist selbst ein Alarm
        return True

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        manager = getattr(self.coordinator, "alarms", None)
        if manager is not None:
            self.async_on_remove(manager.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> int:
        manager = getattr(self.coordinator, "alarms", None)
        return len(manager.active) if manager else 0

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        manager = getattr(self.coordinator, "alarms", None)
        return {"alarms": manager.as_list() if manager else []}

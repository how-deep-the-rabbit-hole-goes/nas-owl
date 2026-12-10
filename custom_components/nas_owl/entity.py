"""Basisklasse der Entitaeten von NAS Owl.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER_HINT, NAME
from .coordinator import NasOwlCoordinator
from .model import NasStatus


class NasOwlEntity(CoordinatorEntity[NasOwlCoordinator]):
    """Gemeinsames Geraet (eine NAS je Konfigurationseintrag) und Namensschema."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: NasOwlCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        uid = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{uid}_{key}"
        status = coordinator.data.status if coordinator.data else None
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)},
            name=entry.title,
            manufacturer=MANUFACTURER_HINT,
            model=(status.model if status and status.model else NAME),
            sw_version=(f"{NAME} App {status.app_version}" if status and status.app_version else None),
            # WD-Dashboard; bei HTTPS gehoert der Port zum Abruf, nicht zum Dashboard
            configuration_url=f"http://{coordinator.host}/"
            if coordinator.https or coordinator.port == 80
            else f"http://{coordinator.host}:{coordinator.port}/",
        )

    @property
    def status(self) -> NasStatus | None:
        data = self.coordinator.data
        return data.status if data else None

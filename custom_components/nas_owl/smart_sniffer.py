"""Zuordnung der NAS-Platten zu Geraeten der Integration SMART Sniffer (DAB-LABS) ueber die Seriennummer.

Die NAS-App liefert nur einen Hash der Seriennummer; SMART Sniffer traegt die Seriennummer im Geraeteregister.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr

from .const import SMART_SNIFFER_DOMAIN
from .model import Disk, match_smart_sniffer


@callback
def async_smart_sniffer_devices(hass: HomeAssistant) -> list[tuple[str, str, str | None]]:
    """(device_id, Seriennummer, Modell) aller SMART-Sniffer-Platten aus dem Geraeteregister."""
    registry = dr.async_get(hass)
    out: list[tuple[str, str, str | None]] = []
    for entry in hass.config_entries.async_entries(SMART_SNIFFER_DOMAIN):
        # empfohlener Weg; registry.devices als Mapping ist ab HA 2026.x veraltet
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if not device.serial_number:
                continue
            if not any(ident[0] == SMART_SNIFFER_DOMAIN for ident in device.identifiers):
                continue
            out.append((device.id, device.serial_number, device.model))
    return out


@callback
def async_smart_sniffer_map(hass: HomeAssistant, disks: tuple[Disk, ...]) -> dict[str, str]:
    """Plattenname -> device_id des passenden SMART-Sniffer-Geraets (Hash oder letzte 4 Zeichen plus Modell)."""
    return match_smart_sniffer(disks, async_smart_sniffer_devices(hass))


@callback
def async_has_smart_sniffer(hass: HomeAssistant) -> bool:
    """Ist SMART Sniffer in Home Assistant eingerichtet?"""
    return bool(hass.config_entries.async_entries(SMART_SNIFFER_DOMAIN))

"""NAS Owl: RAID-, Volume- und Plattenzustand einer WD My Cloud (OS 5) in Home Assistant.

Inoffizielles Community-Projekt, nicht mit Western Digital verbunden. Die Daten liefert die NAS-App nas_owl
als statische Datei /nas_owl/status.json (ohne Anmeldung, nur lesend).
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .alarms import AlarmManager
from .const import DOMAIN
from .coordinator import NasOwlConfigEntry, NasOwlCoordinator
from .frontend import async_register_card, async_unregister_card

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.UPDATE]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Karte einmal je HA-Start bereitstellen."""
    try:
        await async_register_card(hass)
    except Exception as err:  # noqa: BLE001 - ohne Karte laeuft die Integration trotzdem
        _LOGGER.warning("NAS Owl card not registered: %s", err)
    return True


def _known_arrays(hass: HomeAssistant, entry: NasOwlConfigEntry) -> set[str]:
    """Arrays, fuer die es schon Status-Entitaeten gibt: fehlt eines spaeter, meldet die Integration 'fehlt'."""
    uid = entry.unique_id or entry.entry_id
    prefix, suffix = f"{uid}_array_", "_status"
    known: set[str] = set()
    for reg in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id):
        if reg.domain == "sensor" and reg.unique_id.startswith(prefix) and reg.unique_id.endswith(suffix):
            known.add(reg.unique_id[len(prefix) : -len(suffix)])
    return known


async def async_setup_entry(hass: HomeAssistant, entry: NasOwlConfigEntry) -> bool:
    coordinator = NasOwlCoordinator(hass, entry)
    coordinator.known_arrays = _known_arrays(hass, entry)
    await coordinator.async_load_state()
    await coordinator.async_refresh()
    if not coordinator.last_update_success and not coordinator.known_arrays:
        # noch nie Daten gesehen (z. B. App gerade aus): spaeter erneut versuchen
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key=coordinator.last_error or "cannot_connect",
            translation_placeholders={"host": coordinator.host, "schema": "?", "minutes": "?"},
        )
    # Danach laeuft die Integration auch ohne Daten weiter: "NAS-App nicht erreichbar" ist selbst ein Alarm.
    entry.runtime_data = coordinator
    manager = AlarmManager(hass, entry, coordinator)
    coordinator.alarms = manager  # type: ignore[attr-defined]
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await manager.async_setup()
    entry.async_on_unload(coordinator.async_save_state)
    entry.async_on_unload(manager.async_unload)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: NasOwlConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: NasOwlConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: NasOwlConfigEntry) -> None:
    """Letzter Eintrag entfernt: Karte austragen. Gespeicherte Alarme und Zeitanker loeschen."""
    from homeassistant.helpers.storage import Store

    await Store(hass, 1, f"{DOMAIN}.alarms.{entry.entry_id}").async_remove()
    await Store(hass, 1, f"{DOMAIN}.state.{entry.entry_id}").async_remove()
    if not [e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id != entry.entry_id]:
        await async_unregister_card(hass)

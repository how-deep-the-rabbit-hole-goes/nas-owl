"""Diagnosedaten von NAS Owl (Host, ID und Hashes der Seriennummern geschwaerzt).

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import CONF_NOTIFY_TARGETS, TLS_KEYS
from .coordinator import NasOwlConfigEntry

TO_REDACT = {CONF_HOST, "id", "unique_id", "serial_hash", CONF_NOTIFY_TARGETS, "title", *TLS_KEYS}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: NasOwlConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    data = coordinator.data
    manager = getattr(coordinator, "alarms", None)
    return {
        "entry": async_redact_data(
            {"title": entry.title, "unique_id": entry.unique_id, "data": dict(entry.data), "options": dict(entry.options)},
            TO_REDACT,
        ),
        "last_update_success": coordinator.last_update_success,
        "last_error": coordinator.last_error,
        "known_arrays": sorted(coordinator.known_arrays),
        "seen_at": data.seen_at.isoformat() if data else None,
        "status_json": async_redact_data(data.raw, TO_REDACT) if data else None,
        "alarms": [{k: v for k, v in a.items() if k not in ("title", "message")} for a in manager.as_list()] if manager else [],
    }

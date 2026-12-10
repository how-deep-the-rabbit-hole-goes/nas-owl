"""Gemeinsame Konstanten und Helfer der Home-Assistant-Tests.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
from pathlib import Path

try:  # offizielles Testpaket ab HA 2026.11
    from pytest_homeassistant.common import MockConfigEntry, async_capture_events
except ImportError:  # pragma: no cover - Vorgaengerpaket
    from pytest_homeassistant_custom_component.common import MockConfigEntry, async_capture_events

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "md"
DOMAIN = "nas_owl"
UNIQUE_ID = "0f1e2d3c-4b5a-4987-8a6b-5c4d3e2f1a00"
HOST = "192.168.1.20"

__all__ = ["DOMAIN", "FIXTURES", "HOST", "UNIQUE_ID", "MockConfigEntry", "async_capture_events", "entity_id", "load_status"]


def load_status(case: str, **changes) -> dict:
    data = json.loads((FIXTURES / case / "expected.json").read_text())
    data.update(changes)
    return data


def entity_id(hass, platform: str, key: str) -> str | None:
    from homeassistant.helpers import entity_registry as er

    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{UNIQUE_ID}_{key}")

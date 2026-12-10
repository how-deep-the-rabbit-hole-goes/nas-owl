"""Fixtures der Home-Assistant-Tests (brauchen pytest-homeassistant 2026.11.0, siehe tests/README.md).

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

pytest.importorskip("homeassistant")

from .common import DOMAIN, HOST, UNIQUE_ID, MockConfigEntry, load_status


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(request):
    """Custom Integrations erlauben (je nach Paketversion schon in der hass-Fixture enthalten)."""
    try:
        request.getfixturevalue("enable_custom_integrations")
    except pytest.FixtureLookupError:
        pass
    yield


@pytest.fixture
def mock_fetch():
    """Ersetzt den HTTP-Abruf in Coordinator und Config Flow. return_value/side_effect je Test setzen."""
    fetch = AsyncMock(return_value=load_status("01-healthy", generated_at=1000))
    with (
        patch("custom_components.nas_owl.coordinator.fetch_status", fetch),
        patch("custom_components.nas_owl.config_flow.fetch_status", fetch),
    ):
        yield fetch


@pytest.fixture
def config_entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="MyCloudEX2Ultra",
        unique_id=UNIQUE_ID,
        data={"host": HOST, "port": 80},
        options={"disk_source": "app"},
    )
    entry.add_to_hass(hass)
    return entry

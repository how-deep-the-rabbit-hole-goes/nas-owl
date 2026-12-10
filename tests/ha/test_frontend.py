"""Mitgelieferte Karte: Lovelace-Ressource (Storage-Modus) anlegen, bei neuer Version ersetzen, wieder austragen;
im YAML-Modus ueber add_extra_js_url.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.components.lovelace.resources import ResourceStorageCollection

from custom_components.nas_owl import frontend

VERSION = json.loads((Path(frontend.__file__).parent / "manifest.json").read_text())["version"]
URL = f"/nas_owl_static/nas-owl-card.js?v={VERSION}"


async def test_storage_mode_resource_lifecycle(hass):
    resources = ResourceStorageCollection(hass, Mock(async_load=AsyncMock(return_value={})))
    hass.data["lovelace"] = SimpleNamespace(resources=resources, resource_mode="storage")
    hass.http = Mock(async_register_static_paths=AsyncMock())

    await frontend.async_register_card(hass)
    items = resources.async_items()
    assert [i["url"] for i in items] == [URL]
    assert items[0]["type"] == "module"  # HA speichert res_type als type

    # nach einem Update der Integration: alte Version wird ersetzt, nicht doppelt angelegt
    await resources.async_update_item(items[0]["id"], {"res_type": "module", "url": "/nas_owl_static/nas-owl-card.js?v=0.9.0"})
    await frontend.async_register_card(hass)
    assert [i["url"] for i in resources.async_items()] == [URL]
    hass.http.async_register_static_paths.assert_awaited_once()
    config = hass.http.async_register_static_paths.await_args.args[0][0]
    assert config.url_path == "/nas_owl_static" and config.path.endswith("nas_owl/frontend")

    await frontend.async_unregister_card(hass)
    assert resources.async_items() == []


async def test_yaml_mode_uses_extra_js_url(hass):
    hass.data["lovelace"] = SimpleNamespace(resources=Mock(), resource_mode="yaml")
    hass.http = Mock(async_register_static_paths=AsyncMock())
    with (
        patch("homeassistant.components.frontend.add_extra_js_url") as add,
        patch("homeassistant.components.frontend.remove_extra_js_url") as remove,
    ):
        await frontend.async_register_card(hass)
        add.assert_called_once_with(hass, URL)
        await frontend.async_unregister_card(hass)
        remove.assert_called_once_with(hass, URL)


async def test_without_http_nothing_happens(hass):
    hass.http = None
    await frontend.async_register_card(hass)
    assert "nas_owl_frontend" not in hass.data

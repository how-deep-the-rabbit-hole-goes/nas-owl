"""Mitgelieferte Lovelace-Karte (custom:nas-owl-card) bereitstellen.

Statischer Pfad + Lovelace-Ressource (Storage-Modus) bzw. add_extra_js_url (YAML-Modus).
Die Version haengt als ?v=<version> an der URL, damit Browser nach einem Update die neue Karte laden.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL_BASE = "/nas_owl_static"
CARD_FILE = "nas-owl-card.js"
CARD_URL = f"{URL_BASE}/{CARD_FILE}"
_DATA_KEY = f"{DOMAIN}_frontend"


def _resources(hass: HomeAssistant):
    """Lovelace-Ressourcen im Storage-Modus, sonst None (YAML-Modus oder Lovelace nicht geladen)."""
    try:
        from homeassistant.components.lovelace.resources import ResourceStorageCollection
    except ImportError:  # pragma: no cover
        return None
    lovelace = hass.data.get("lovelace")
    resources = getattr(lovelace, "resources", None)
    if resources is None and isinstance(lovelace, dict):  # aeltere Versionen
        resources = lovelace.get("resources")
    return resources if isinstance(resources, ResourceStorageCollection) else None


async def async_register_card(hass: HomeAssistant) -> None:
    """Einmal je HA-Start: Pfad registrieren und die Karte als Modul laden lassen."""
    # spaet importieren: frontend/http/lovelace sind nur after_dependencies (Tests laufen auch ohne sie)
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    if getattr(hass, "http", None) is None:  # z. B. in Tests ohne http-Komponente
        _LOGGER.debug("http is not loaded - the card is not registered")
        return
    state = hass.data.setdefault(_DATA_KEY, {})
    integration = await async_get_integration(hass, DOMAIN)
    url = f"{CARD_URL}?v={integration.version}"
    if not state.get("static"):
        await hass.http.async_register_static_paths(
            [StaticPathConfig(URL_BASE, str(Path(__file__).parent / "frontend"), True)]
        )
        state["static"] = True
    resources = _resources(hass)
    if resources is not None:
        try:
            await resources.async_get_info()
            for item in resources.async_items():
                if str(item.get("url", "")).split("?")[0] == CARD_URL:
                    if item["url"] != url:
                        await resources.async_update_item(item["id"], {"res_type": "module", "url": url})
                    break
            else:
                await resources.async_create_item({"res_type": "module", "url": url})
            state["mode"] = "resource"
            return
        except Exception as err:  # noqa: BLE001 - die Karte ist Zugabe, die Integration laeuft auch ohne
            _LOGGER.warning("Cannot register the card as a Lovelace resource (%s) - using add_extra_js_url", err)
    if state.get("extra_url") != url:
        add_extra_js_url(hass, url)
        state["extra_url"] = url
    state["mode"] = "extra_js"


async def async_unregister_card(hass: HomeAssistant) -> None:
    """Nach dem Entfernen des letzten Eintrags: Ressource bzw. Modul wieder austragen."""
    from homeassistant.components.frontend import remove_extra_js_url

    state = hass.data.get(_DATA_KEY, {})
    resources = _resources(hass)
    if resources is not None:
        try:
            await resources.async_get_info()
            for item in list(resources.async_items()):
                if str(item.get("url", "")).split("?")[0] == CARD_URL:
                    await resources.async_delete_item(item["id"])
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Lovelace resource not removed: %s", err)
    if state.get("extra_url"):
        remove_extra_js_url(hass, state.pop("extra_url"))

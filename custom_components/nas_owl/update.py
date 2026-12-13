"""Update-Entitaet fuer die NAS-App (wie bei SMART Sniffer: Home Assistant installiert nichts auf der NAS).

Zeigt an, wenn die App auf der NAS aelter ist als die Version, die diese Integration erwartet, und fuehrt
mit einer Anleitung durch die manuelle Installation im WD-Dashboard.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from awesomeversion import AwesomeVersion, AwesomeVersionException
from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import NAS_APP_VERSION, PROJECT_URL, RELEASE_URL
from .coordinator import NasOwlConfigEntry, NasOwlCoordinator
from .entity import NasOwlEntity

PARALLEL_UPDATES = 0

_NOTES = {
    "de": """**NAS-App NAS Owl {latest}** (installiert: {installed})

Home Assistant installiert nichts auf der NAS. So geht das Update von Hand:

1. Die Datei `MyCloudEX2Ultra_nas_owl_{latest}.bin` (bzw. für dein Modell) aus den Releases laden: {release_url}
   und die SHA-256-Prüfsumme vergleichen.
2. WD-Dashboard öffnen → **Apps** → **App manuell installieren** → die .bin-Datei wählen.
   Die vorhandene App wird ersetzt; Geräte-ID und Agent bleiben erhalten.
3. Etwa 1 Minute warten. Diese Anzeige verschwindet, sobald die NAS die neue Version meldet.

Anleitung und Änderungen: {project_url}
""",
    "en": """**NAS app NAS Owl {latest}** (installed: {installed})

Home Assistant never installs anything on the NAS. To update by hand:

1. Download `MyCloudEX2Ultra_nas_owl_{latest}.bin` (or the file for your model) from {release_url}
   and compare the SHA-256 checksum.
2. Open the WD dashboard → **Apps** → **Install an App manually** → choose the .bin file.
   The existing app is replaced; device ID and agent are kept.
3. Wait about a minute. This notice disappears once the NAS reports the new version.

Guide and changes: {project_url}
""",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NasOwlConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([NasOwlAppUpdate(entry.runtime_data)])


class NasOwlAppUpdate(NasOwlEntity, UpdateEntity):
    """Version der NAS-App gegenueber der erwarteten Version."""

    _attr_translation_key = "app"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_supported_features = UpdateEntityFeature.RELEASE_NOTES
    _attr_release_url = RELEASE_URL
    _attr_title = "NAS Owl NAS app"

    def __init__(self, coordinator: NasOwlCoordinator) -> None:
        super().__init__(coordinator, "app_update")

    @property
    def installed_version(self) -> str | None:
        status = self.status
        return status.app_version if status and status.app_version not in (None, "?") else None

    @property
    def latest_version(self) -> str | None:
        installed = self.installed_version
        if installed is None:
            return NAS_APP_VERSION
        try:
            if AwesomeVersion(installed) >= AwesomeVersion(NAS_APP_VERSION):
                return installed  # gleich oder neuer: kein Update anzeigen
        except AwesomeVersionException:
            return NAS_APP_VERSION
        return NAS_APP_VERSION

    async def async_release_notes(self) -> str | None:
        lang = "de" if (self.hass.config.language or "en").lower().startswith("de") else "en"
        return _NOTES[lang].format(
            latest=self.latest_version,
            installed=self.installed_version or "?",
            release_url=RELEASE_URL,
            project_url=PROJECT_URL,
        )

"""DataUpdateCoordinator von NAS Owl: holt status.json jede Minute und erkennt veraltete Daten.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    AppNotFound,
    CannotConnect,
    CertificateError,
    InvalidCa,
    InvalidResponse,
    NasOwlError,
    Tls,
    UnsupportedSchema,
    fetch_status,
)
from .const import (
    CONF_HTTPS,
    DEFAULT_PORT,
    DOMAIN,
    PROJECT_URL,
    STALE_GRACE_S,
    STALE_INTERVALS,
    SUPPORTED_SCHEMA,
    UPDATE_INTERVAL_S,
)
from .model import InvalidStatusError, NasStatus, parse_status, resolve_seen_at

_LOGGER = logging.getLogger(__name__)
STATE_STORAGE_VERSION = 1

type NasOwlConfigEntry = ConfigEntry[NasOwlCoordinator]


@dataclass(frozen=True, slots=True)
class NasOwlData:
    """Was die Entitaeten sehen: das geparste status.json und wann HA diesen Stand zuerst gesehen hat."""

    status: NasStatus
    seen_at: datetime
    raw: dict


class NasOwlCoordinator(DataUpdateCoordinator[NasOwlData]):
    """Holt status.json; Daten gelten als veraltet, wenn sie sich 3 Schreibintervalle lang nicht aendern."""

    config_entry: NasOwlConfigEntry

    def __init__(self, hass: HomeAssistant, entry: NasOwlConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.data[CONF_HOST]}",
            update_interval=timedelta(seconds=UPDATE_INTERVAL_S),
            always_update=False,
        )
        self.host: str = entry.data[CONF_HOST]
        self.port: int = entry.data.get(CONF_PORT, DEFAULT_PORT)
        self.session = async_get_clientsession(hass)
        self.https: bool = bool(entry.data.get(CONF_HTTPS))
        self.tls: Tls | None = Tls.from_data(entry.data) if self.https else None
        self._ssl_check: Any = None
        self.known_arrays: set[str] = set()
        self.last_error: str | None = None
        self.failing_since: datetime | None = None
        self.previous_uptime_s: int | None = None
        self.restart_detected_at: datetime | None = None
        self._last_key: tuple[int | None, int | None] | None = None
        self._seen_at: datetime | None = None
        self._restored: bool = False
        self._store: Store[dict[str, Any]] = Store(hass, STATE_STORAGE_VERSION, f"{DOMAIN}.state.{entry.entry_id}")

    async def async_load_state(self) -> None:
        """Letzten bekannten Zeitanker laden, damit 'zuletzt aktiv' nach HA-Neustart nicht zur Startzeit springt."""
        stored = await self._store.async_load()
        if not isinstance(stored, dict):
            return
        seen_raw = stored.get("seen_at")
        seen = dt_util.parse_datetime(seen_raw) if isinstance(seen_raw, str) else None
        if seen is None:
            return
        self._seen_at = dt_util.as_utc(seen)
        key_raw = stored.get("last_key")
        if (
            isinstance(key_raw, list)
            and len(key_raw) == 2
            and all(v is None or (isinstance(v, int) and not isinstance(v, bool)) for v in key_raw)
        ):
            self._last_key = (key_raw[0], key_raw[1])
        prev_up = stored.get("previous_uptime_s")
        if isinstance(prev_up, int) and not isinstance(prev_up, bool) and prev_up >= 0:
            self.previous_uptime_s = prev_up
        self._restored = True

    def _state_dict(self) -> dict[str, Any]:
        return {
            "last_key": list(self._last_key) if self._last_key is not None else None,
            "seen_at": self._seen_at.isoformat() if self._seen_at is not None else None,
            "previous_uptime_s": self.previous_uptime_s,
        }

    async def async_save_state(self) -> None:
        """Zeitanker beim Entladen sofort speichern."""
        if self._seen_at is not None:
            await self._store.async_save(self._state_dict())

    @property
    def issue_id(self) -> str:
        return f"unsupported_schema_{self.config_entry.entry_id}"

    @property
    def certificate_issue_id(self) -> str:
        return f"certificate_{self.config_entry.entry_id}"

    def _fail(self, key: str, **placeholders: str) -> UpdateFailed:
        self.last_error = key
        if self.failing_since is None:
            self.failing_since = dt_util.utcnow()
        return UpdateFailed(translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders or None)

    async def _async_update_data(self) -> NasOwlData:
        try:
            if self.tls is not None and self._ssl_check is None:
                self._ssl_check = await self.hass.async_add_executor_job(self.tls.ssl)
            raw = await fetch_status(self.session, self.host, self.port, tls=self.tls, ssl_check=self._ssl_check)
        except UnsupportedSchema as err:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self.issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="unsupported_schema",
                translation_placeholders={"schema": str(err.schema), "supported": str(SUPPORTED_SCHEMA), "url": PROJECT_URL},
                learn_more_url=PROJECT_URL,
            )
            raise self._fail("unsupported_schema", schema=str(err.schema)) from err
        except (CertificateError, InvalidCa) as err:
            _LOGGER.warning("HTTPS certificate check for %s failed: %s", self.host, err)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                self.certificate_issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.ERROR,
                translation_key="certificate",
                translation_placeholders={"host": self.host},
            )
            raise self._fail("certificate", host=self.host) from err
        except (AppNotFound, CannotConnect, InvalidResponse) as err:
            _LOGGER.debug("Fetching status from %s failed: %s", self.host, err)
            raise self._fail(err.key, host=self.host) from err
        except NasOwlError as err:  # pragma: no cover - Sicherheitsnetz
            raise self._fail("cannot_connect", host=self.host) from err
        ir.async_delete_issue(self.hass, DOMAIN, self.issue_id)
        ir.async_delete_issue(self.hass, DOMAIN, self.certificate_issue_id)

        try:
            status = parse_status(raw)
        except InvalidStatusError as err:
            raise self._fail("invalid_response", host=self.host) from err

        unique_id = self.config_entry.unique_id
        if unique_id and status.id and status.id != unique_id:
            raise self._fail("wrong_device", host=self.host)

        now = dt_util.utcnow()
        key = (status.generated_at, status.uptime_s)
        new_seen = resolve_seen_at(
            now=now,
            key=key,
            uptime_s=status.uptime_s,
            interval_s=status.interval_s,
            last_key=self._last_key,
            last_seen_at=self._seen_at,
            previous_uptime_s=self.previous_uptime_s,
            restored=self._restored,
        )
        changed = key != self._last_key or self._seen_at is None or new_seen != self._seen_at
        if changed:
            if (
                self.previous_uptime_s is not None
                and status.uptime_s is not None
                and status.uptime_s < self.previous_uptime_s
            ):
                self.restart_detected_at = now
            if status.uptime_s is not None:
                self.previous_uptime_s = status.uptime_s
            self._last_key = key
            self._seen_at = new_seen
            self._store.async_delay_save(self._state_dict, 5)
        self._restored = False
        age = (now - self._seen_at).total_seconds()
        if age > STALE_INTERVALS * status.interval_s + STALE_GRACE_S:
            raise self._fail("stale", minutes=str(int(age // 60)))

        self.last_error = None
        self.failing_since = None
        self.known_arrays.update(a.name for a in status.arrays)
        return NasOwlData(status=status, seen_at=self._seen_at, raw=raw)

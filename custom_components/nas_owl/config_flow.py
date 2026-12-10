"""Einrichtung von NAS Owl: Erkennung per mDNS (_nas-owl._tcp) oder DHCP, manuelle Eingabe, gefuehrte App-Installation,
Wahl der Plattenwerte (SMART Sniffer oder eigene Grundwerte), Neukonfiguration und Alarm-Optionen.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .alarms import invalid_targets, parse_targets
from .api import (
    AppNotFound,
    CannotConnect,
    CertificateError,
    CertInfo,
    InvalidCa,
    InvalidHost,
    InvalidResponse,
    Tls,
    UnsupportedSchema,
    fetch_status,
    format_fingerprint,
    read_certificate,
    valid_host,
)
from .const import (
    CONF_DISK_SOURCE,
    CONF_DISK_TEMP_MAX,
    CONF_HTTPS,
    CONF_NOTIFY_MIN_SEVERITY,
    CONF_NOTIFY_PERSISTENT,
    CONF_NOTIFY_TARGETS,
    CONF_TLS_CA,
    CONF_TLS_MODE,
    CONF_UNREACHABLE_MIN,
    CONF_VOLUME_FULL_PCT,
    DEFAULT_DISK_TEMP_MAX,
    DEFAULT_HTTPS_PORT,
    DEFAULT_NOTIFY_MIN_SEVERITY,
    DEFAULT_NOTIFY_PERSISTENT,
    DEFAULT_NOTIFY_TARGETS,
    DEFAULT_PORT,
    DEFAULT_UNREACHABLE_MIN,
    DEFAULT_VOLUME_FULL_PCT,
    DISK_SOURCE_APP,
    DISK_SOURCE_SMART_SNIFFER,
    DISK_SOURCES,
    DOMAIN,
    PROJECT_URL,
    RELEASE_URL,
    SEVERITIES,
    STATUS_PATH,
    TLS_CA,
    TLS_FINGERPRINT,
    TLS_KEYS,
    TLS_PUBLIC,
)
from .model import InvalidStatusError, NasStatus, parse_status
from .smart_sniffer import async_has_smart_sniffer

_LOGGER = logging.getLogger(__name__)
SMART_SNIFFER_LINK = "https://my.home-assistant.io/redirect/marketplace_repository/?owner=DAB-LABS&repository=smart-sniffer&category=integration"


def _host_schema() -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST): str,
            vol.Optional(CONF_PORT, default=DEFAULT_PORT): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            vol.Optional(CONF_HTTPS, default=False): bool,
        }
    )


def _disk_schema(default: str) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_DISK_SOURCE, default=default): SelectSelector(
                SelectSelectorConfig(options=DISK_SOURCES, translation_key=CONF_DISK_SOURCE, mode=SelectSelectorMode.LIST)
            )
        }
    )


class NasOwlConfigFlow(ConfigFlow, domain=DOMAIN):
    """Konfigurationsablauf."""

    VERSION = 1
    MINOR_VERSION = 1

    def __init__(self) -> None:
        self._host: str = ""
        self._port: int = DEFAULT_PORT
        self._https: bool = False
        self._tls: Tls | None = None
        self._cert: CertInfo | None = None
        self._status: NasStatus | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> NasOwlOptionsFlow:
        return NasOwlOptionsFlow()

    async def _probe(self, host: str, port: int, tls: Tls | None = None) -> NasStatus:
        if not valid_host(host):
            raise InvalidHost
        ssl_check = await self.hass.async_add_executor_job(tls.ssl) if tls else None
        raw = await fetch_status(async_get_clientsession(self.hass), host, port, tls=tls, ssl_check=ssl_check)
        try:
            return parse_status(raw)
        except InvalidStatusError as err:
            raise InvalidResponse(str(err)) from err

    async def _check(self) -> str | None:
        """status.json mit den gewaehlten Einstellungen abrufen; Fehler als Schluessel fuer `errors`."""
        try:
            self._status = await self._probe(self._host, self._port, self._tls)
        except (AppNotFound, CertificateError, CannotConnect, UnsupportedSchema, InvalidResponse, InvalidCa, InvalidHost) as err:
            return err.key
        return None if self._status.id else "no_id"

    def _read_input(self, user_input: dict[str, Any]) -> None:
        self._host = user_input[CONF_HOST].strip()
        self._https = bool(user_input.get(CONF_HTTPS, False))
        port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
        # Wer HTTPS waehlt und den Port nicht anfasst, meint WDs HTTPS-Port
        self._port = DEFAULT_HTTPS_PORT if self._https and port == DEFAULT_PORT else port
        self._tls = None

    def _data(self) -> dict[str, Any]:
        data: dict[str, Any] = {CONF_HOST: self._host, CONF_PORT: self._port}
        if self._https and self._tls is not None:
            data.update({CONF_HTTPS: True, **self._tls.as_data()})
        return data

    async def _connect(self, errors: dict[str, str]) -> ConfigFlowResult | None:
        """Nach der Adresseingabe: Hostname pruefen, bei HTTPS das Zertifikat lesen, sonst status.json abrufen."""
        if not valid_host(self._host):
            errors[CONF_HOST] = "invalid_host"
            return None
        if self._https:
            try:
                self._cert = await self.hass.async_add_executor_job(read_certificate, self._host, self._port)
            except CannotConnect:
                errors["base"] = "cannot_connect"
                return None
            return await self.async_step_tls()
        error = await self._check()
        if error == "app_not_found" and self.source != SOURCE_RECONFIGURE:
            return await self.async_step_app_missing()
        if error:
            errors["base"] = error
            return None
        return await self._finish()

    async def _finish(self) -> ConfigFlowResult:
        assert self._status is not None and self._status.id
        await self.async_set_unique_id(self._status.id)
        if self.source == SOURCE_RECONFIGURE:
            self._abort_if_unique_id_mismatch(reason="wrong_device")
            entry = self._get_reconfigure_entry()
            kept = {k: v for k, v in entry.data.items() if k not in (CONF_HTTPS, *TLS_KEYS)}
            return self.async_update_reload_and_abort(entry, data={**kept, **self._data()})
        self._abort_if_unique_id_configured(updates=self._data())
        return await self.async_step_disks()

    def _placeholders(self) -> dict[str, str]:
        return {
            "host": self._host,
            "path": STATUS_PATH,
            "release_url": RELEASE_URL,
            "project_url": PROJECT_URL,
            "smart_sniffer_link": SMART_SNIFFER_LINK,
            "model": (self._status.model if self._status and self._status.model else "?"),
            "version": (self._status.app_version if self._status and self._status.app_version else "?"),
        }

    # ---------- manuell ----------

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._read_input(user_input)
            if (result := await self._connect(errors)) is not None:
                return result
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                _host_schema(), {CONF_HOST: self._host, CONF_PORT: self._port, CONF_HTTPS: self._https}
            ),
            errors=errors,
            description_placeholders=self._placeholders(),
        )

    async def async_step_tls(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """HTTPS: Zertifikat zeigen und waehlen, wie es bei jedem Abruf geprueft wird."""
        assert self._cert is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            mode = user_input[CONF_TLS_MODE]
            if mode == TLS_PUBLIC and self._cert.trusted:
                self._tls = Tls(TLS_PUBLIC, name=self._cert.name)
            elif mode == TLS_FINGERPRINT:
                self._tls = Tls(TLS_FINGERPRINT, fingerprint=self._cert.fingerprint)
            elif mode == TLS_CA:
                pem = str(user_input.get(CONF_TLS_CA, "")).strip()
                try:
                    info = await self.hass.async_add_executor_job(read_certificate, self._host, self._port, pem or None)
                except InvalidCa:
                    errors[CONF_TLS_CA] = "invalid_ca"
                except CannotConnect:
                    errors["base"] = "cannot_connect"
                else:
                    if not pem or not info.trusted:
                        errors[CONF_TLS_CA] = "ca_mismatch"
                    else:
                        self._tls = Tls(TLS_CA, name=info.name, ca=pem)
            if self._tls is not None and not errors:
                if error := await self._check():
                    errors["base"] = error
                    self._tls = None
                else:
                    return await self._finish()
        modes = [TLS_PUBLIC, TLS_FINGERPRINT, TLS_CA] if self._cert.trusted else [TLS_FINGERPRINT, TLS_CA]
        schema = vol.Schema(
            {
                vol.Required(CONF_TLS_MODE, default=modes[0]): SelectSelector(
                    SelectSelectorConfig(options=modes, translation_key=CONF_TLS_MODE, mode=SelectSelectorMode.LIST)
                ),
                vol.Optional(CONF_TLS_CA): TextSelector(TextSelectorConfig(multiline=True)),
            }
        )
        return self.async_show_form(
            step_id="tls",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "host": self._host,
                "port": str(self._port),
                "name": self._cert.name or "–",
                "issuer": self._cert.issuer or "–",
                "valid_until": self._cert.not_after or "–",
                "fingerprint": format_fingerprint(self._cert.fingerprint),
            },
        )

    async def async_step_app_missing(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Webserver da, App fehlt: Anleitung zeigen, dann erneut pruefen oder andere Adresse."""
        return self.async_show_menu(
            step_id="app_missing",
            menu_options=["retry", "user"],
            description_placeholders=self._placeholders(),
        )

    async def async_step_retry(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if await self._check():
            return await self.async_step_app_missing()
        return await self._finish()

    # ---------- mDNS ----------

    def _discovery_updates(self) -> dict[str, Any]:
        """Erkennung zieht die Adresse nach; Port nur bei Eintraegen ohne HTTPS (dort bleibt der HTTPS-Port)."""
        entry = self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, self.unique_id) if self.unique_id else None
        if entry is not None and entry.data.get(CONF_HTTPS):
            return {CONF_HOST: self._host}
        return {CONF_HOST: self._host, CONF_PORT: self._port}

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        if discovery_info.ip_address.version == 6:
            return self.async_abort(reason="not_ipv4")
        self._host = str(discovery_info.ip_address)
        self._port = discovery_info.port or DEFAULT_PORT
        announced = discovery_info.properties.get("id")
        if isinstance(announced, str) and len(announced) == 36:
            await self.async_set_unique_id(announced)
            self._abort_if_unique_id_configured(updates=self._discovery_updates())
        try:
            self._status = await self._probe(self._host, self._port)
        except UnsupportedSchema:
            return self.async_abort(reason="unsupported_schema")
        except (AppNotFound, CannotConnect, InvalidResponse):
            return self.async_abort(reason="cannot_connect")
        if not self._status.id:
            return self.async_abort(reason="no_id")
        await self.async_set_unique_id(self._status.id)
        self._abort_if_unique_id_configured(updates=self._discovery_updates())
        self.context["title_placeholders"] = {"name": self._status.model or self._host}
        return await self.async_step_discovery_confirm()

    # ---------- DHCP (Rueckfall ohne mDNS; folgt einer neuen IP-Adresse) ----------

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """WD-Geraet mit Standardnamen per DHCP gesehen: nur weiter, wenn dort die NAS-Owl-App antwortet."""
        self._host = discovery_info.ip
        self._port = DEFAULT_PORT
        try:
            self._status = await self._probe(self._host, self._port)
        except UnsupportedSchema:
            return self.async_abort(reason="unsupported_schema")
        except (AppNotFound, CannotConnect, InvalidResponse):
            return self.async_abort(reason="not_nas_owl")
        if not self._status.id:
            return self.async_abort(reason="no_id")
        await self.async_set_unique_id(self._status.id)
        # nur die Adresse nachziehen; ein von Hand gesetzter Port bleibt
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        self.context["title_placeholders"] = {"name": self._status.model or self._host}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_disks()
        self._set_confirm_only()
        return self.async_show_form(step_id="discovery_confirm", description_placeholders=self._placeholders())

    # ---------- Plattenwerte ----------

    async def async_step_disks(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not async_has_smart_sniffer(self.hass):
            # ohne SMART Sniffer: eigene Grundwerte der NAS-App (falls die App welche liefert)
            return self._create(DISK_SOURCE_APP)
        if user_input is not None:
            return self._create(user_input[CONF_DISK_SOURCE])
        return self.async_show_form(
            step_id="disks",
            data_schema=_disk_schema(DISK_SOURCE_SMART_SNIFFER),
            description_placeholders=self._placeholders(),
        )

    def _create(self, disk_source: str) -> ConfigFlowResult:
        assert self._status is not None
        title = self._status.model or self._host
        return self.async_create_entry(title=title, data=self._data(), options={CONF_DISK_SOURCE: disk_source})

    # ---------- neue Adresse ----------

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            self._read_input(user_input)
            if (result := await self._connect(errors)) is not None:
                return result
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                _host_schema(),
                {
                    CONF_HOST: entry.data[CONF_HOST],
                    CONF_PORT: entry.data.get(CONF_PORT, DEFAULT_PORT),
                    CONF_HTTPS: entry.data.get(CONF_HTTPS, False),
                },
            ),
            errors=errors,
        )


class NasOwlOptionsFlow(OptionsFlow):
    """Optionen: Plattenwerte und Alarme."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"invalid": ""}
        if user_input is not None:
            targets = parse_targets(user_input.get(CONF_NOTIFY_TARGETS, ""))
            bad = invalid_targets(self.hass, targets)
            if bad:
                errors[CONF_NOTIFY_TARGETS] = "invalid_target"
                placeholders["invalid"] = ", ".join(bad)
            else:
                user_input[CONF_NOTIFY_TARGETS] = ", ".join(targets)
                for key in (CONF_VOLUME_FULL_PCT, CONF_DISK_TEMP_MAX, CONF_UNREACHABLE_MIN):
                    if key in user_input:
                        user_input[key] = int(user_input[key])
                return self.async_create_entry(data={**self.config_entry.options, **user_input})
        options = {**self.config_entry.options, **(user_input or {})}
        fields: dict[Any, Any] = {}
        if async_has_smart_sniffer(self.hass) or options.get(CONF_DISK_SOURCE) == DISK_SOURCE_SMART_SNIFFER:
            fields[vol.Required(CONF_DISK_SOURCE, default=options.get(CONF_DISK_SOURCE, DISK_SOURCE_APP))] = SelectSelector(
                SelectSelectorConfig(options=DISK_SOURCES, translation_key=CONF_DISK_SOURCE, mode=SelectSelectorMode.LIST)
            )
        fields[vol.Required(CONF_NOTIFY_PERSISTENT, default=options.get(CONF_NOTIFY_PERSISTENT, DEFAULT_NOTIFY_PERSISTENT))] = BooleanSelector()
        fields[vol.Required(CONF_NOTIFY_MIN_SEVERITY, default=options.get(CONF_NOTIFY_MIN_SEVERITY, DEFAULT_NOTIFY_MIN_SEVERITY))] = SelectSelector(
            SelectSelectorConfig(options=SEVERITIES, translation_key=CONF_NOTIFY_MIN_SEVERITY, mode=SelectSelectorMode.DROPDOWN)
        )
        fields[vol.Optional(CONF_NOTIFY_TARGETS, default=options.get(CONF_NOTIFY_TARGETS, DEFAULT_NOTIFY_TARGETS))] = TextSelector(
            TextSelectorConfig(multiline=False)
        )
        fields[vol.Required(CONF_VOLUME_FULL_PCT, default=options.get(CONF_VOLUME_FULL_PCT, DEFAULT_VOLUME_FULL_PCT))] = NumberSelector(
            NumberSelectorConfig(min=50, max=99, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="%")
        )
        fields[vol.Required(CONF_DISK_TEMP_MAX, default=options.get(CONF_DISK_TEMP_MAX, DEFAULT_DISK_TEMP_MAX))] = NumberSelector(
            NumberSelectorConfig(min=35, max=75, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="°C")
        )
        fields[vol.Required(CONF_UNREACHABLE_MIN, default=options.get(CONF_UNREACHABLE_MIN, DEFAULT_UNREACHABLE_MIN))] = NumberSelector(
            NumberSelectorConfig(min=5, max=1440, step=1, mode=NumberSelectorMode.BOX, unit_of_measurement="min")
        )
        return self.async_show_form(step_id="init", data_schema=vol.Schema(fields), errors=errors, description_placeholders=placeholders)

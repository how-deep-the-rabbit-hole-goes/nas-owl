"""Abruf von status.json bei der NAS (nur lesend, ohne Anmeldung). Ohne Home Assistant nutzbar.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import aiohttp

from .const import (
    CONF_TLS_CA,
    CONF_TLS_FINGERPRINT,
    CONF_TLS_MODE,
    CONF_TLS_NAME,
    MAX_RESPONSE_BYTES,
    REQUEST_TIMEOUT_S,
    STATUS_PATH,
    SUPPORTED_SCHEMA,
    TLS_CA,
    TLS_FINGERPRINT,
)


class NasOwlError(Exception):
    """Basisklasse; `key` passt zu den Uebersetzungen (config.error.* bzw. exceptions.*)."""

    key = "unknown"


class CannotConnect(NasOwlError):
    """NAS nicht erreichbar (Netz, Zeitlimit, Verbindung abgelehnt)."""

    key = "cannot_connect"


class AppNotFound(NasOwlError):
    """Webserver antwortet, aber /nas_owl/status.json fehlt: App nicht installiert oder ausgeschaltet."""

    key = "app_not_found"


class InvalidResponse(NasOwlError):
    """Antwort ist kein gueltiges status.json (zu gross, kein JSON, falsche Form)."""

    key = "invalid_response"


class UnsupportedSchema(NasOwlError):
    """status.json hat ein neueres Schema, als diese Integration kennt."""

    key = "unsupported_schema"

    def __init__(self, schema: int) -> None:
        super().__init__(f"schema {schema}")
        self.schema = schema


class InvalidHost(NasOwlError):
    """Eingabe ist weder Hostname noch IP-Adresse (z. B. mit http://, Pfad, Port oder Benutzer)."""

    key = "invalid_host"


_LABEL = r"[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?"
_HOSTNAME = re.compile(rf"(?:{_LABEL}\.)*{_LABEL}\.?")


def valid_host(host: str) -> bool:
    """IPv4- oder IPv6-Adresse oder DNS-Name; alles andere wuerde die URL veraendern."""
    host = host.strip()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return len(host) <= 253 and _HOSTNAME.fullmatch(host) is not None
    return True


class CertificateError(NasOwlError):
    """HTTPS: Zertifikat nicht bestanden (Kette, Name, Ablauf oder Fingerabdruck)."""

    key = "certificate"


class InvalidCa(NasOwlError):
    """Die eingefuegte eigene CA ist kein lesbares PEM-Zertifikat."""

    key = "invalid_ca"


@dataclass(frozen=True)
class Tls:
    """Wie das HTTPS-Zertifikat der NAS geprueft wird."""

    mode: str  # TLS_PUBLIC, TLS_FINGERPRINT oder TLS_CA
    name: str | None = None  # erwarteter Zertifikatsname (public, ca)
    fingerprint: str | None = None  # SHA-256 des Zertifikats, 64 Hex-Zeichen (fingerprint)
    ca: str | None = None  # PEM der eigenen CA (ca)

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> Tls:
        return cls(data[CONF_TLS_MODE], data.get(CONF_TLS_NAME), data.get(CONF_TLS_FINGERPRINT), data.get(CONF_TLS_CA))

    def as_data(self) -> dict[str, Any]:
        return {CONF_TLS_MODE: self.mode, CONF_TLS_NAME: self.name, CONF_TLS_FINGERPRINT: self.fingerprint, CONF_TLS_CA: self.ca}

    def ssl(self) -> ssl.SSLContext | aiohttp.Fingerprint:
        """Pruefobjekt fuer aiohttp. Laedt CA-Listen von der Platte: in Home Assistant im Executor aufrufen."""
        if self.mode == TLS_FINGERPRINT:
            return aiohttp.Fingerprint(bytes.fromhex(self.fingerprint or ""))
        try:
            return ssl.create_default_context(cadata=self.ca if self.mode == TLS_CA else None)
        except (ssl.SSLError, ValueError) as err:
            raise InvalidCa(str(err)) from err


@dataclass(frozen=True)
class CertInfo:
    """Zertifikat der NAS, wie es die Einrichtung zeigt."""

    fingerprint: str  # SHA-256, 64 Hex-Zeichen
    trusted: bool  # Kette mit oeffentlichen CAs (bzw. der eigenen CA) geprueft, ohne Namenspruefung
    name: str | None = None  # erster DNS-Name (sonst IP oder CN), nur wenn trusted
    issuer: str | None = None
    not_after: str | None = None


def format_fingerprint(fingerprint: str) -> str:
    """'ab12…' -> 'AB:12:…'"""
    return ":".join(fingerprint[i : i + 2] for i in range(0, len(fingerprint), 2)).upper()


def _name_of(cert: Mapping[str, Any]) -> str | None:
    san = cert.get("subjectAltName", ())
    for kind in ("DNS", "IP Address"):
        for k, value in san:
            if k == kind:
                return value
    for rdn in cert.get("subject", ()):
        for k, value in rdn:
            if k == "commonName":
                return value
    return None


def _issuer_of(cert: Mapping[str, Any]) -> str | None:
    parts = dict(item for rdn in cert.get("issuer", ()) for item in rdn)
    text = " ".join(p for p in (parts.get("organizationName"), parts.get("commonName")) if p)
    return text or None


def read_certificate(host: str, port: int, ca: str | None = None, timeout: float = REQUEST_TIMEOUT_S) -> CertInfo:
    """Zertifikat der NAS lesen und die Kette pruefen (oeffentliche CAs oder `ca`), ohne Namenspruefung.

    Blockierend: in Home Assistant im Executor aufrufen. Wirft CannotConnect oder InvalidCa.
    """
    # Nur um den Fingerabdruck anzuzeigen (auch bei selbst signierten Zertifikaten): ueber diese Verbindung
    # geht keine Anfrage, und es wird nichts von ihr verwendet ausser dem Zertifikat selbst.
    raw = ssl.create_default_context()
    raw.check_hostname = False
    raw.verify_mode = ssl.CERT_NONE
    try:
        verify = ssl.create_default_context(cadata=ca)
    except (ssl.SSLError, ValueError) as err:
        raise InvalidCa(str(err)) from err
    verify.check_hostname = False
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock, raw.wrap_socket(sock) as tls:
            der = tls.getpeercert(binary_form=True)
    except (OSError, ssl.SSLError) as err:
        raise CannotConnect(str(err) or err.__class__.__name__) from err
    if not der:
        raise CannotConnect("no certificate")
    fingerprint = hashlib.sha256(der).hexdigest()
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock, verify.wrap_socket(sock) as tls:
            cert = tls.getpeercert() or {}
    except ssl.SSLCertVerificationError:
        return CertInfo(fingerprint=fingerprint, trusted=False)
    except (OSError, ssl.SSLError) as err:
        raise CannotConnect(str(err) or err.__class__.__name__) from err
    return CertInfo(fingerprint, True, _name_of(cert), _issuer_of(cert), cert.get("notAfter"))


def build_url(host: str, port: int, path: str = STATUS_PATH, https: bool = False) -> str:
    """URL zu status.json; IPv6-Adressen in eckigen Klammern, Standardport weglassen."""
    host = host.strip()
    try:
        if ipaddress.ip_address(host).version == 6:
            host = f"[{host}]"
    except ValueError:
        pass
    netloc = host if port == (443 if https else 80) else f"{host}:{port}"
    return f"{'https' if https else 'http'}://{netloc}{path}"


async def fetch_status(
    session: aiohttp.ClientSession,
    host: str,
    port: int,
    *,
    path: str = STATUS_PATH,
    timeout: float = REQUEST_TIMEOUT_S,
    tls: Tls | None = None,
    ssl_check: ssl.SSLContext | aiohttp.Fingerprint | None = None,
) -> dict[str, Any]:
    """status.json holen und grob pruefen. Gibt das rohe JSON-Objekt zurueck.

    Mit `tls` per HTTPS; `ssl_check` ist das vorbereitete `tls.ssl()` (sonst wird es hier gebaut, blockierend).
    """
    url = build_url(host, port, path, https=tls is not None)
    extra: dict[str, Any] = {}
    if tls is not None:
        extra["ssl"] = ssl_check if ssl_check is not None else tls.ssl()
        if tls.mode != TLS_FINGERPRINT and tls.name:
            extra["server_hostname"] = tls.name
    try:
        async with session.get(
            url,
            timeout=aiohttp.ClientTimeout(total=timeout),
            allow_redirects=False,
            headers={"Accept": "application/json", "Cache-Control": "no-cache"},
            **extra,
        ) as resp:
            if resp.status in (301, 302, 303, 307, 308, 401, 403, 404):
                raise AppNotFound(f"HTTP {resp.status} for {url}")
            if resp.status != 200:
                raise CannotConnect(f"HTTP {resp.status} for {url}")
            if resp.content_length is not None and resp.content_length > MAX_RESPONSE_BYTES:
                raise InvalidResponse("response too large")
            # bis zum Ende lesen: ein einzelnes read() liefert nur, was schon da ist (ueber TLS oft ein Teil)
            body = bytearray()
            async for chunk in resp.content.iter_any():
                body += chunk
                if len(body) > MAX_RESPONSE_BYTES:
                    raise InvalidResponse("response too large")
    except NasOwlError:
        raise
    except (aiohttp.ServerFingerprintMismatch, aiohttp.ClientConnectorCertificateError) as err:
        raise CertificateError(str(err) or err.__class__.__name__) from err
    except (TimeoutError, aiohttp.ClientError, OSError) as err:
        raise CannotConnect(str(err) or err.__class__.__name__) from err
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as err:
        # z. B. eine HTML-Seite: kein NAS Owl (oder ein Geraet ohne App, etwa My Cloud Home)
        raise InvalidResponse("response is not JSON") from err
    if not isinstance(data, dict):
        raise InvalidResponse("JSON is not an object")
    schema = data.get("schema")
    if isinstance(schema, bool) or not isinstance(schema, int):
        raise InvalidResponse("field 'schema' is missing")
    if schema > SUPPORTED_SCHEMA:
        raise UnsupportedSchema(schema)
    if schema < 1:
        raise InvalidResponse("invalid schema")
    return data

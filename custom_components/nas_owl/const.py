"""Konstanten der Integration NAS Owl (nas_owl).

Bewusst ohne Import von Home Assistant, damit Modell, API und Alarmregeln auch ohne HA getestet werden koennen.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "nas_owl"
NAME: Final = "NAS Owl"
MANUFACTURER_HINT: Final = "Western Digital"

# NAS-App, die diese Version der Integration erwartet (Update-Entitaet)
NAS_APP_VERSION: Final = "1.0.3"
NAS_APP_NAME: Final = "nas_owl"
PROJECT_URL: Final = "https://github.com/how-deep-the-rabbit-hole-goes/nas-owl"
RELEASE_URL: Final = f"{PROJECT_URL}/releases"

DEFAULT_PORT: Final = 80
# WDs Webserver liefert dieselben Dateien auch per HTTPS auf 8543 (Let's-Encrypt-Zertifikat fuer *.remotewd.com)
DEFAULT_HTTPS_PORT: Final = 8543
STATUS_PATH: Final = "/nas_owl/status.json"

# HTTPS (optional): Pruefung ueber oeffentliche CAs mit erwartetem Zertifikatsnamen, festen SHA-256-Fingerabdruck
# oder eine eigene CA
CONF_HTTPS: Final = "https"
CONF_TLS_MODE: Final = "tls_mode"
CONF_TLS_NAME: Final = "tls_name"
CONF_TLS_FINGERPRINT: Final = "tls_fingerprint"
CONF_TLS_CA: Final = "tls_ca"
TLS_PUBLIC: Final = "public"
TLS_FINGERPRINT: Final = "fingerprint"
TLS_CA: Final = "ca"
TLS_KEYS: Final = (CONF_TLS_MODE, CONF_TLS_NAME, CONF_TLS_FINGERPRINT, CONF_TLS_CA)
SUPPORTED_SCHEMA: Final = 1
MAX_RESPONSE_BYTES: Final = 262_144
REQUEST_TIMEOUT_S: Final = 10

# Home Assistant fragt jede Minute ab; die NAS schreibt alle 300 s (bei laufendem Abgleich alle 60 s).
UPDATE_INTERVAL_S: Final = 60
# Daten gelten als veraltet, wenn sie sich so viele Schreibintervalle lang nicht geaendert haben.
STALE_INTERVALS: Final = 3
STALE_GRACE_S: Final = 60

CONF_DISK_SOURCE: Final = "disk_source"
DISK_SOURCE_APP: Final = "app"
DISK_SOURCE_SMART_SNIFFER: Final = "smart_sniffer"
DISK_SOURCES: Final = [DISK_SOURCE_SMART_SNIFFER, DISK_SOURCE_APP]
SMART_SNIFFER_DOMAIN: Final = "smart_sniffer"

# Alarme (Optionen)
CONF_NOTIFY_PERSISTENT: Final = "notify_persistent"
CONF_NOTIFY_TARGETS: Final = "notify_targets"
CONF_NOTIFY_MIN_SEVERITY: Final = "notify_min_severity"
CONF_VOLUME_FULL_PCT: Final = "volume_full_pct"
CONF_DISK_TEMP_MAX: Final = "disk_temp_max"
CONF_UNREACHABLE_MIN: Final = "unreachable_minutes"

DEFAULT_NOTIFY_PERSISTENT: Final = True
DEFAULT_NOTIFY_TARGETS: Final = ""
DEFAULT_NOTIFY_MIN_SEVERITY: Final = "warning"
DEFAULT_VOLUME_FULL_PCT: Final = 90
DEFAULT_DISK_TEMP_MAX: Final = 55
DEFAULT_UNREACHABLE_MIN: Final = 15

SEVERITIES: Final = ["info", "warning", "critical"]
EVENT_ALARM: Final = "nas_owl_alarm"

ARRAY_STATUSES: Final = [
    "ok",
    "degraded",
    "rebuilding",
    "rebuild_delayed",
    "resyncing",
    "resync_delayed",
    "resync_pending",
    "checking",
    "repairing",
    "reshaping",
    "frozen",
    "inactive",
    "failed",
    "missing",
    "unknown",
]
# Zustaende, bei denen das Array keine volle Redundanz hat oder nicht laeuft
PROBLEM_STATUSES: Final = frozenset({"degraded", "rebuilding", "rebuild_delayed", "inactive", "failed", "missing", "unknown"})
REBUILD_STATUSES: Final = frozenset({"rebuilding", "rebuild_delayed"})
FAILURE_STATUSES: Final = frozenset({"degraded", "inactive", "failed", "missing"})
RUNNING_STATUSES: Final = frozenset(
    {"rebuilding", "rebuild_delayed", "resyncing", "resync_delayed", "checking", "repairing", "reshaping"}
)

SYNC_ACTIONS: Final = ["idle", "resync", "recover", "check", "repair", "reshape", "frozen"]
ARRAY_ROLES: Final = ["data", "swap", "system"]

# Member-Zustaende (sysfs dev-*/state), die einen Plattenfehler im Verbund anzeigen
MEMBER_FAULT_TOKENS: Final = frozenset({"faulty", "write_error", "want_replacement", "blocked"})

"""Statische Pruefungen ohne Home Assistant: Manifest, Uebersetzungen, Icons, hacs.json, Karte, NAS-App.

Ersetzt nicht hassfest und die HACS-Action (die laufen spaeter in GitHub Actions), faengt aber die
haeufigsten Fehler frueh ab.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

from core_loader import const

ROOT = Path(__file__).resolve().parents[2]
CC = ROOT / "custom_components" / "nas_owl"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _keys(obj, prefix=""):
    out = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out |= _keys(v, f"{prefix}{k}.")
    else:
        out.add(prefix.rstrip("."))
    return out


def test_manifest():
    m = _json(CC / "manifest.json")
    keys = list(m)
    assert keys[:2] == ["domain", "name"] and keys[2:] == sorted(keys[2:]), "hassfest: domain, name, dann alphabetisch"
    assert m["domain"] == const.DOMAIN == "nas_owl" and m["name"] == "NAS Owl"
    assert m["config_flow"] is True and m["iot_class"] == "local_polling" and m["integration_type"] == "device"
    assert re.fullmatch(r"\d+\.\d+\.\d+", m["version"])
    assert m["zeroconf"] == ["_nas-owl._tcp.local."]
    assert m["requirements"] == []
    assert "quality_scale" not in m


def test_versions_are_consistent():
    """Integration (Manifest, Karte, pyproject) und NAS-App (apkg.rc, NAS_APP_VERSION) haben je eine eigene Version.

    So braucht eine reine Aenderung an der Integration oder Karte keine neue NAS-App.
    """
    m = _json(CC / "manifest.json")
    card = (CC / "frontend" / "nas-owl-card.js").read_text()
    assert f'CARD_VERSION = "{m["version"]}"' in card
    pyproject = (ROOT / "pyproject.toml").read_text()
    assert re.search(rf'^version = "{re.escape(m["version"])}"$', pyproject, re.MULTILINE)
    rc = (ROOT / "nas-app" / "nas_owl" / "apkg.rc").read_text()
    assert re.search(r"^Package:\s+nas_owl$", rc, re.MULTILINE)
    app_version = re.search(r"^Version:\s+(\S+)", rc, re.MULTILINE).group(1)
    assert app_version == const.NAS_APP_VERSION
    assert re.fullmatch(r"\d+\.\d+\.\d+", app_version)

    def key(v):
        return tuple(int(x) for x in v.split("."))

    assert key(app_version) <= key(m["version"]), "die Integration kennt keine neuere NAS-App als sich selbst"


def test_docs_name_current_version():
    """Anleitung, README und Changelog nennen die Version der Integration; Anleitung und Datenformat die der NAS-App
    (sonst veraltet der Dateiname der .bin)."""
    version = _json(CC / "manifest.json")["version"]
    app = const.NAS_APP_VERSION
    guide = (ROOT / "docs" / "INSTALLATION.de.md").read_text(encoding="utf-8")
    assert guide.startswith(f"# NAS Owl – Installationsanleitung (Version {version})")
    assert f"MyCloudEX2Ultra_nas_owl_{app}.bin" in guide
    assert f"NAS-App {app}" in guide
    guide_en = (ROOT / "docs" / "INSTALLATION.en.md").read_text(encoding="utf-8")
    assert guide_en.startswith(f"# NAS Owl – Installation guide (version {version})")
    assert f"MyCloudEX2Ultra_nas_owl_{app}.bin" in guide_en and f"NAS app {app}" in guide_en
    for readme, words in (("README.md", ("integration", "NAS app")), ("README.de.md", ("Integration", "NAS-App"))):
        assert f"**Version:** {words[0]} {version}, {words[1]} {app}" in (ROOT / readme).read_text(encoding="utf-8"), readme
    assert f'"version": "{app}"' in (ROOT / "docs" / "status-json.md").read_text(encoding="utf-8")
    assert f"## [{version}] - " in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_translations_en_de_have_same_keys():
    en = _json(CC / "translations" / "en.json")
    de = _json(CC / "translations" / "de.json")
    assert _keys(en) == _keys(de)
    text = json.dumps(en)
    assert "[%key:" not in text, "Custom Integrations koennen keine [%key:...%]-Verweise nutzen"


def test_translation_keys_used_in_code_exist():
    en = _json(CC / "translations" / "en.json")
    code = "\n".join(p.read_text() for p in CC.glob("*.py"))
    used = set(re.findall(r'translation_key="([a-z_]+)"', code)) | set(re.findall(r'_attr_translation_key = "([a-z_]+)"', code))
    entity_keys = {k for platform in en["entity"].values() for k in platform}
    selector_keys = set(en["selector"])
    exception_keys = set(en["exceptions"])
    issue_keys = set(en["issues"])
    missing = {k for k in used if k not in entity_keys | selector_keys | exception_keys | issue_keys}
    assert not missing, missing
    for key in ("cannot_connect", "app_not_found", "invalid_response", "unsupported_schema", "stale", "wrong_device"):
        assert key in exception_keys


def test_enum_states_are_translated():
    for lang in ("en", "de"):
        t = _json(CC / "translations" / f"{lang}.json")["entity"]["sensor"]
        assert set(t["array_status"]["state"]) == set(const.ARRAY_STATUSES)
        assert set(t["array_sync_action"]["state"]) == set(const.SYNC_ACTIONS)
        sel = _json(CC / "translations" / f"{lang}.json")["selector"]
        assert set(sel["disk_source"]["options"]) == set(const.DISK_SOURCES)
        assert set(sel["notify_min_severity"]["options"]) == set(const.SEVERITIES)


def test_icons_reference_existing_entities():
    icons = _json(CC / "icons.json")["entity"]
    en = _json(CC / "translations" / "en.json")["entity"]
    for platform, entries in icons.items():
        for key in entries:
            assert key in en[platform], f"{platform}.{key}"


def test_brand_icons_are_png_with_right_size():
    for name, size in (("icon.png", 256), ("icon@2x.png", 512), ("dark_icon.png", 256), ("dark_icon@2x.png", 512)):
        data = (CC / "brand" / name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (size, size)


def test_logo_svgs_exist():
    for name in ("logo.svg", "logo-dark.svg"):
        text = (ROOT / "docs" / "images" / name).read_text(encoding="utf-8")
        assert text.startswith("<svg ") and 'viewBox="0 0 100 100"' in text


def test_hacs_json_and_license():
    hacs = _json(ROOT / "hacs.json")
    assert hacs["name"] == "NAS Owl"
    assert hacs["homeassistant"] == "2026.11.0"
    assert (ROOT / "LICENSE").read_text().startswith("MIT License")


def test_card_is_shipped_and_has_no_remote_imports():
    card = (CC / "frontend" / "nas-owl-card.js").read_text()
    assert 'customElements.define("nas-owl-card"' in card
    assert not re.search(r"^\s*import\s", card, re.MULTILINE), "Karte ohne Importe (kein Build, kein CDN)"
    assert "http://" not in card.replace("http://www.w3.org", "")


def test_nas_app_has_no_awk_and_no_mdadm():
    for script in (ROOT / "nas-app" / "nas_owl").glob("*.sh"):
        code = "\n".join(line for line in script.read_text().splitlines() if not line.lstrip().startswith("#"))
        assert not re.search(r"\bawk\b", code), script.name
        assert not re.search(r"\bmdadm\b", code), script.name


def test_nas_app_writes_only_ram_paths():
    common = (ROOT / "nas-app" / "nas_owl" / "common.sh").read_text()
    for var in ("WEB_DIR=$R/var/www/", "RUN=$R/tmp/", "AVAHI_DIR=$R/etc/avahi/", "AGENT_LOG=$RUN/", "LOG=$RUN/log"):
        assert var in common, var

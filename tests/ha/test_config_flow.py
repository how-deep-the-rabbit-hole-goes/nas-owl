"""Config Flow: manuell, App fehlt (gefuehrte Installation), mDNS, DHCP, SMART-Sniffer-Wahl, Neukonfiguration, Optionen.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from ipaddress import ip_address
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_RECONFIGURE, SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from custom_components.nas_owl.api import (
    AppNotFound,
    CannotConnect,
    CertificateError,
    CertInfo,
    InvalidCa,
    InvalidResponse,
    Tls,
    UnsupportedSchema,
)

from .common import DOMAIN, HOST, UNIQUE_ID, MockConfigEntry, load_status

ZC = ZeroconfServiceInfo(
    ip_address=ip_address(HOST),
    ip_addresses=[ip_address(HOST)],
    hostname="MyCloudEX2Ultra.local.",
    name="NAS Owl MyCloudEX2Ultra._nas-owl._tcp.local.",
    port=80,
    type="_nas-owl._tcp.local.",
    properties={"id": UNIQUE_ID, "path": "/nas_owl/status.json", "version": "1.0.3", "schema": "1"},
)

DHCP = DhcpServiceInfo(ip=HOST, hostname="mycloudex2ultra", macaddress="0000c0123456")


@pytest.fixture(autouse=True)
def no_setup():
    with patch("custom_components.nas_owl.async_setup_entry", return_value=True):
        yield


async def _start_user(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    return result


async def test_user_flow_without_smart_sniffer(hass, mock_fetch):
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": f" {HOST} ", "port": 80})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "MyCloudEX2Ultra"
    assert result["data"] == {"host": HOST, "port": 80}
    assert result["options"] == {"disk_source": "app"}
    assert result["result"].unique_id == UNIQUE_ID
    assert mock_fetch.await_args.args[1:] == (HOST, 80)


async def test_user_flow_with_smart_sniffer_asks_for_disk_source(hass, mock_fetch):
    MockConfigEntry(domain="smart_sniffer", title="SMART Sniffer (MyCloudEX2Ultra)", data={}).add_to_hass(hass)
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "disks"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"disk_source": "smart_sniffer"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"disk_source": "smart_sniffer"}


async def test_app_missing_shows_guide_and_retries(hass, mock_fetch):
    mock_fetch.side_effect = AppNotFound("HTTP 404")
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80})
    assert result["type"] is FlowResultType.MENU and result["step_id"] == "app_missing"
    assert set(result["menu_options"]) == {"retry", "user"}
    # noch immer keine App: wieder das Menue
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "retry"})
    assert result["type"] is FlowResultType.MENU
    mock_fetch.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "retry"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.parametrize(
    ("exc", "error"),
    [
        (CannotConnect("timeout"), "cannot_connect"),
        (InvalidResponse("html"), "invalid_response"),
        (UnsupportedSchema(2), "unsupported_schema"),
    ],
)
async def test_user_flow_errors_and_recovery(hass, mock_fetch, exc, error):
    mock_fetch.side_effect = exc
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": error}
    mock_fetch.side_effect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_rejects_url_as_host(hass, mock_fetch):
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "http://nas/x", "port": 80})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"host": "invalid_host"}
    mock_fetch.assert_not_called()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_without_device_id(hass, mock_fetch):
    mock_fetch.return_value = load_status("01-healthy", id=None)
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "no_id"}


async def test_user_flow_already_configured_updates_host(hass, mock_fetch, config_entry):
    result = await _start_user(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "192.168.1.99", "port": 80})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert config_entry.data["host"] == "192.168.1.99"


async def test_zeroconf_flow(hass, mock_fetch):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZC)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "discovery_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"host": HOST, "port": 80}


async def test_zeroconf_already_configured_without_fetch(hass, mock_fetch, config_entry):
    mock_fetch.side_effect = CannotConnect("darf nicht gebraucht werden")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZC)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"


async def test_zeroconf_cannot_connect(hass, mock_fetch):
    mock_fetch.side_effect = CannotConnect("x")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZC)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "cannot_connect"


async def test_zeroconf_ipv6_aborts(hass, mock_fetch):
    v6 = ZeroconfServiceInfo(
        ip_address=ip_address("fe80::1"),
        ip_addresses=[ip_address("fe80::1")],
        hostname=ZC.hostname,
        name=ZC.name,
        port=80,
        type=ZC.type,
        properties={},
    )
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_ZEROCONF}, data=v6)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "not_ipv4"


async def test_reconfigure_changes_host(hass, mock_fetch, config_entry):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": config_entry.entry_id}
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "192.168.1.21", "port": 8080})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert config_entry.data == {"host": "192.168.1.21", "port": 8080}


async def test_reconfigure_rejects_other_nas(hass, mock_fetch, config_entry):
    mock_fetch.return_value = load_status("01-healthy", id="11111111-2222-4333-8444-555555555555")
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": config_entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": "192.168.1.21", "port": 80})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "wrong_device"
    assert config_entry.data["host"] == HOST


async def test_options_flow_validates_notify_targets(hass, mock_fetch, config_entry):
    calls = []

    async def _notify(call):
        calls.append(call)

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"notify_targets": "notify.gibt_es_nicht", "volume_full_pct": 85}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"notify_targets": "invalid_target"}
    hass.services.async_register("notify", "test_phone", _notify)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"notify_targets": " notify.test_phone ;", "volume_full_pct": 85.0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options["notify_targets"] == "notify.test_phone"
    assert config_entry.options["volume_full_pct"] == 85
    assert config_entry.options["disk_source"] == "app"


async def test_forms_serialize_for_the_frontend(hass, mock_fetch, config_entry):
    """So wandelt HA die Formulare fuer das Frontend um (data_entry_flow._prepare_result_json)."""
    import probatio
    from homeassistant.helpers import config_validation as cv

    def serialize(result):
        return probatio.to_field_list(result["data_schema"], custom_serializer=cv.custom_serializer)

    user = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    names = [f["name"] for f in serialize(user)]
    assert names == ["host", "port", "https"]

    MockConfigEntry(domain="smart_sniffer", data={}).add_to_hass(hass)
    mock_fetch.return_value = load_status("01-healthy", id="11111111-2222-4333-8444-555555555555")
    flow = await _start_user(hass)
    disks = await hass.config_entries.flow.async_configure(flow["flow_id"], {"host": "192.168.1.30", "port": 80})
    assert disks["step_id"] == "disks"
    assert serialize(disks)[0]["selector"]["select"]["options"] == ["smart_sniffer", "app"]

    options = await hass.config_entries.options.async_init(config_entry.entry_id)
    fields = {f["name"]: f for f in serialize(options)}
    assert set(fields) == {
        "disk_source",
        "notify_persistent",
        "notify_min_severity",
        "notify_targets",
        "volume_full_pct",
        "disk_temp_max",
        "unreachable_minutes",
    }
    assert fields["volume_full_pct"]["selector"]["number"]["max"] == 99


async def test_zeroconf_matcher_is_registered(hass):
    from homeassistant.loader import async_get_zeroconf

    matchers = await async_get_zeroconf(hass)
    assert any(m["domain"] == DOMAIN for m in matchers.get("_nas-owl._tcp.local.", []))


async def test_dhcp_flow_new_device(hass, mock_fetch):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "discovery_confirm"
    assert mock_fetch.await_args.args[1:] == (HOST, 80)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"host": HOST, "port": 80}
    assert result["result"].unique_id == UNIQUE_ID


async def test_dhcp_follows_new_ip_and_keeps_port(hass, mock_fetch):
    entry = MockConfigEntry(domain=DOMAIN, title="MyCloudEX2Ultra", unique_id=UNIQUE_ID, data={"host": "192.168.1.99", "port": 8080})
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data == {"host": HOST, "port": 8080}


@pytest.mark.parametrize("error", [AppNotFound("404"), CannotConnect("aus"), InvalidResponse("kein JSON")])
async def test_dhcp_other_wd_device_aborts_quietly(hass, mock_fetch, error):
    mock_fetch.side_effect = error
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "not_nas_owl"


async def test_dhcp_unsupported_schema(hass, mock_fetch):
    mock_fetch.side_effect = UnsupportedSchema(2)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "unsupported_schema"


async def test_dhcp_matcher_is_registered(hass):
    """Standardnamen der OS5-Geraete (MyCloudEX2Ultra, MyCloudPR4100 ...) mit WD-MAC, nicht die My Cloud Home (MyCloud-XXXXXX)."""
    from fnmatch import fnmatch

    from homeassistant.loader import async_get_dhcp

    matchers = [m for m in await async_get_dhcp(hass) if m["domain"] == DOMAIN]
    assert matchers == [{"domain": DOMAIN, "hostname": "mycloud[!-]*", "macaddress": "0000C0*"}]
    pattern = matchers[0]["hostname"]
    assert fnmatch("mycloudex2ultra", pattern) and fnmatch("mycloudpr4100", pattern)
    assert not fnmatch("mycloud-abc123", pattern) and not fnmatch("fritz.box", pattern)


# ---------- HTTPS ----------

CERT_PUBLIC = CertInfo(
    fingerprint="ab" * 32, trusted=True, name="nas.example.test", issuer="Test CA", not_after="Jan  1 00:00:00 2030 GMT"
)
CERT_SELF = CertInfo(fingerprint="cd" * 32, trusted=False)
READ_CERT = "custom_components.nas_owl.config_flow.read_certificate"


async def _start_https(hass, cert, source=None, entry=None):
    if source == SOURCE_RECONFIGURE:
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": source, "entry_id": entry.entry_id})
    else:
        result = await _start_user(hass)
    with patch(READ_CERT, return_value=cert):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80, "https": True})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "tls"
    return result


def _offered_modes(result):
    return next(v for k, v in result["data_schema"].schema.items() if k == "tls_mode").config["options"]


async def test_https_with_public_certificate(hass, mock_fetch):
    result = await _start_https(hass, CERT_PUBLIC)
    assert result["description_placeholders"]["name"] == "nas.example.test"
    assert _offered_modes(result) == ["public", "fingerprint", "ca"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tls_mode": "public"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "host": HOST,
        "port": 8543,
        "https": True,
        "tls_mode": "public",
        "tls_name": "nas.example.test",
        "tls_fingerprint": None,
        "tls_ca": None,
    }
    assert mock_fetch.call_args.kwargs["tls"] == Tls("public", name="nas.example.test")
    assert mock_fetch.call_args.args[2] == 8543


async def test_https_self_signed_pins_the_fingerprint(hass, mock_fetch):
    result = await _start_https(hass, CERT_SELF)
    assert result["description_placeholders"]["fingerprint"].startswith("CD:CD:")
    assert _offered_modes(result) == ["fingerprint", "ca"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tls_mode": "fingerprint"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["tls_fingerprint"] == "cd" * 32 and result["data"]["tls_name"] is None


async def test_https_own_ca(hass, mock_fetch):
    result = await _start_https(hass, CERT_SELF)
    with patch(READ_CERT, side_effect=InvalidCa("no PEM")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tls_mode": "ca", "tls_ca": "junk"})
    assert result["errors"] == {"tls_ca": "invalid_ca"}
    with patch(READ_CERT, return_value=CERT_SELF):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tls_mode": "ca", "tls_ca": "PEM"})
    assert result["errors"] == {"tls_ca": "ca_mismatch"}
    signed = CertInfo(fingerprint="cd" * 32, trusted=True, name="nas.test", issuer="Own CA")
    with patch(READ_CERT, return_value=signed), patch("custom_components.nas_owl.api.Tls.ssl", return_value=None):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tls_mode": "ca", "tls_ca": "PEM"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["tls_ca"] == "PEM" and result["data"]["tls_name"] == "nas.test"


async def test_https_certificate_error_and_unreachable(hass, mock_fetch):
    result = await _start_https(hass, CERT_PUBLIC)
    mock_fetch.side_effect = CertificateError("name mismatch")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tls_mode": "public"})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"base": "certificate"}

    result = await _start_user(hass)
    with patch(READ_CERT, side_effect=CannotConnect("refused")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 8543, "https": True})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_zeroconf_keeps_https_settings(hass, mock_fetch):
    data = {"host": "192.168.1.99", "port": 8543, "https": True, "tls_mode": "fingerprint", "tls_fingerprint": "ab" * 32}
    entry = MockConfigEntry(domain=DOMAIN, title="MyCloudEX2Ultra", unique_id=UNIQUE_ID, data=data)
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_ZEROCONF}, data=ZC)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert entry.data == {**data, "host": HOST}


async def test_reconfigure_to_https_and_back(hass, mock_fetch, config_entry):
    result = await _start_https(hass, CERT_PUBLIC, SOURCE_RECONFIGURE, config_entry)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"tls_mode": "public"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    assert config_entry.data["https"] is True and config_entry.data["port"] == 8543
    assert config_entry.data["tls_name"] == "nas.example.test"

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_RECONFIGURE, "entry_id": config_entry.entry_id}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": HOST, "port": 80, "https": False})
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data == {"host": HOST, "port": 80}

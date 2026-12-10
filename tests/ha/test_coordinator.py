"""Einrichtung, Coordinator und Entitaeten: Zustaende, veraltete Daten, App weg, andere NAS, Schema, fehlendes Array.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.nas_owl.api import AppNotFound, CannotConnect, CertificateError, UnsupportedSchema
from custom_components.nas_owl.const import NAS_APP_VERSION
from custom_components.nas_owl.diagnostics import async_get_config_entry_diagnostics

from .common import DOMAIN, HOST, UNIQUE_ID, MockConfigEntry, entity_id, load_status


async def _setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    return entry.runtime_data


async def _refresh(hass, coordinator):
    await coordinator.async_refresh()
    await hass.async_block_till_done()


def _state(hass, platform, key):
    eid = entity_id(hass, platform, key)
    assert eid, f"{platform} {key} fehlt"
    return hass.states.get(eid)


async def test_rebuild_states(hass, mock_fetch, config_entry):
    mock_fetch.return_value = load_status("03-recovery-delayed", generated_at=1000)
    coordinator = await _setup(hass, config_entry)
    assert coordinator.host == HOST
    status = _state(hass, "sensor", "array_md1_status")
    assert status.state == "rebuilding"
    assert status.attributes["role"] == "data"
    assert [m["symbol"] for m in status.attributes["members"]] == ["R", "U"]
    assert float(_state(hass, "sensor", "array_md1_progress").state) == 17.3
    finish = dt_util.parse_datetime(_state(hass, "sensor", "array_md1_finish").state)
    expected = coordinator.data.seen_at + timedelta(seconds=20544)
    assert abs((finish - expected).total_seconds()) <= 1
    assert _state(hass, "sensor", "array_md0_status").state == "rebuild_delayed"
    assert _state(hass, "binary_sensor", "problem").state == STATE_ON
    assert _state(hass, "binary_sensor", "reachable").state == STATE_ON
    assert float(_state(hass, "sensor", "volume_hd_a2_used_pct").state) == 32.1


async def test_healthy_and_update_entity(hass, mock_fetch, config_entry):
    await _setup(hass, config_entry)
    assert _state(hass, "sensor", "array_md1_status").state == "ok"
    assert _state(hass, "sensor", "array_md1_progress").state == "unknown"
    assert _state(hass, "binary_sensor", "problem").state == STATE_OFF
    assert _state(hass, "sensor", "alarms").state == "0"
    update = _state(hass, "update", "app_update")
    assert update.state == STATE_OFF
    assert update.attributes["installed_version"] == NAS_APP_VERSION


async def test_outdated_app_shows_update(hass, mock_fetch, config_entry):
    raw = load_status("01-healthy", generated_at=1000)
    raw["app"] = {"name": "nas_owl", "version": "0.9.0"}
    mock_fetch.return_value = raw
    await _setup(hass, config_entry)
    update = _state(hass, "update", "app_update")
    assert update.state == STATE_ON
    assert update.attributes["latest_version"] == NAS_APP_VERSION


async def test_stale_data_makes_entities_unavailable(hass, mock_fetch, config_entry):
    coordinator = await _setup(hass, config_entry)
    # gleiche Daten, aber vor 20 Minuten zuletzt geaendert (3 x 300 s + 60 s Toleranz = 16 min)
    coordinator._seen_at = dt_util.utcnow() - timedelta(minutes=20)
    await _refresh(hass, coordinator)
    assert coordinator.last_update_success is False
    assert coordinator.last_error == "stale"
    assert _state(hass, "sensor", "array_md1_status").state == STATE_UNAVAILABLE
    assert _state(hass, "binary_sensor", "reachable").state == STATE_OFF
    # neue Daten: wieder da
    mock_fetch.return_value = load_status("01-healthy", generated_at=2000)
    await _refresh(hass, coordinator)
    assert _state(hass, "sensor", "array_md1_status").state == "ok"


async def test_app_gone_keeps_reachable_sensor(hass, mock_fetch, config_entry):
    coordinator = await _setup(hass, config_entry)
    mock_fetch.side_effect = AppNotFound("HTTP 404")
    await _refresh(hass, coordinator)
    reachable = _state(hass, "binary_sensor", "reachable")
    assert reachable.state == STATE_OFF
    assert reachable.attributes["last_error"] == "app_not_found"
    assert _state(hass, "sensor", "array_md1_status").state == STATE_UNAVAILABLE
    assert _state(hass, "sensor", "alarms").state == "0"


async def test_other_nas_at_same_address(hass, mock_fetch, config_entry):
    coordinator = await _setup(hass, config_entry)
    mock_fetch.return_value = load_status("01-healthy", generated_at=2000, id="11111111-2222-4333-8444-555555555555")
    await _refresh(hass, coordinator)
    assert coordinator.last_error == "wrong_device"


async def test_unsupported_schema_creates_and_clears_repair(hass, mock_fetch, config_entry):
    coordinator = await _setup(hass, config_entry)
    issue_id = f"unsupported_schema_{config_entry.entry_id}"
    mock_fetch.side_effect = UnsupportedSchema(2)
    await _refresh(hass, coordinator)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    mock_fetch.side_effect = None
    mock_fetch.return_value = load_status("01-healthy", generated_at=3000)
    await _refresh(hass, coordinator)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_missing_array_after_restart_is_reported(hass, mock_fetch, config_entry):
    await _setup(hass, config_entry)
    assert _state(hass, "sensor", "array_md0_status").state == "ok"
    await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    raw = load_status("01-healthy", generated_at=5000)
    raw["arrays"] = [a for a in raw["arrays"] if a["name"] != "md0"]
    mock_fetch.return_value = raw
    coordinator = await _setup(hass, config_entry)
    assert "md0" in coordinator.known_arrays
    assert _state(hass, "sensor", "array_md0_status").state == "missing"
    assert _state(hass, "binary_sensor", "problem").state == STATE_ON


async def test_first_setup_without_data_retries(hass, mock_fetch, config_entry):
    mock_fetch.side_effect = CannotConnect("aus")
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_later_setup_without_data_still_loads(hass, mock_fetch, config_entry):
    await _setup(hass, config_entry)
    await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    mock_fetch.side_effect = AppNotFound("Volume weg")
    await _setup(hass, config_entry)
    assert _state(hass, "binary_sensor", "reachable").state == STATE_OFF
    assert _state(hass, "sensor", "alarms").state == "0"


async def test_nas_restart_detected(hass, mock_fetch, config_entry):
    coordinator = await _setup(hass, config_entry)
    mock_fetch.return_value = load_status("01-healthy", generated_at=2000, uptime_s=120)
    await _refresh(hass, coordinator)
    assert coordinator.restart_detected_at is not None


async def test_diagnostics_are_redacted(hass, mock_fetch, config_entry):
    mock_fetch.return_value = load_status("10-ex2ultra", generated_at=1000)
    await _setup(hass, config_entry)
    diag = await async_get_config_entry_diagnostics(hass, config_entry)
    text = str(diag)
    assert HOST not in text and UNIQUE_ID not in text
    assert "e2f19ce1458b8777" not in text  # Hash der Seriennummer
    assert diag["status_json"]["arrays"][0]["name"] == "md1"


async def test_unload(hass, mock_fetch, config_entry):
    await _setup(hass, config_entry)
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_smart_sniffer_mapping_by_serial_tail(hass, mock_fetch):
    """Ohne Hash (WD-Firmware ohne sha256sum): Zuordnung ueber die letzten 4 Zeichen plus Modell."""
    from homeassistant.helpers import device_registry as dr

    from .common import MockConfigEntry

    ss_entry = MockConfigEntry(domain="smart_sniffer", title="SMART Sniffer (MyCloudEX2Ultra)", data={})
    ss_entry.add_to_hass(hass)
    dev_reg = dr.async_get(hass)
    ss_device = dev_reg.async_get_or_create(
        config_entry_id=ss_entry.entry_id,
        identifiers={("smart_sniffer", "wd-wx12d1234567")},
        serial_number="WD-WX12D1234567",
        model="WDC WD40EFAX-68JH4N1",
        name="MyCloudEX2Ultra WDC WD40EFAX-68JH4N1 (WD-WX12D1234567)",
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="MyCloudEX2Ultra",
        unique_id=UNIQUE_ID,
        data={"host": HOST, "port": 80},
        options={"disk_source": "smart_sniffer"},
    )
    entry.add_to_hass(hass)
    raw = load_status("10-ex2ultra", generated_at=1000)
    for disk in raw["disks"]:
        disk["serial_hash"] = None
    mock_fetch.return_value = raw
    await _setup(hass, entry)
    sda = _state(hass, "sensor", "disk_sda_last_active")
    assert sda.attributes["serial_tail"] == "4567"
    assert sda.attributes["smart_sniffer_device_id"] == ss_device.id
    assert _state(hass, "sensor", "disk_sdb_last_active").attributes["smart_sniffer_device_id"] is None


async def test_last_active_and_last_update_survive_restart(hass, mock_fetch, config_entry):
    """Nach einem HA-Neustart springt 'zuletzt aktiv' bei unveraenderter status.json nicht zur Startzeit."""
    mock_fetch.return_value = load_status("10-ex2ultra", generated_at=1000)
    coordinator = await _setup(hass, config_entry)
    earlier = dt_util.utcnow() - timedelta(seconds=120)
    coordinator._seen_at = earlier
    await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator2 = await _setup(hass, config_entry)
    assert abs((coordinator2.data.seen_at - earlier).total_seconds()) <= 1
    last_update = dt_util.parse_datetime(_state(hass, "sensor", "last_update").state)
    assert abs((last_update - earlier).total_seconds()) <= 1


async def test_https_certificate_error_creates_and_clears_repair(hass, mock_fetch):
    data = {"host": HOST, "port": 8543, "https": True, "tls_mode": "fingerprint", "tls_fingerprint": "ab" * 32}
    entry = MockConfigEntry(domain=DOMAIN, title="MyCloudEX2Ultra", unique_id=UNIQUE_ID, data=data, options={"disk_source": "app"})
    entry.add_to_hass(hass)
    coordinator = await _setup(hass, entry)
    assert mock_fetch.call_args.kwargs["tls"].mode == "fingerprint" and mock_fetch.call_args.args[2] == 8543
    issue_id = f"certificate_{entry.entry_id}"
    mock_fetch.side_effect = CertificateError("fingerprint mismatch")
    await _refresh(hass, coordinator)
    assert coordinator.last_error == "certificate"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None
    mock_fetch.side_effect = None
    mock_fetch.return_value = load_status("01-healthy", generated_at=3000)
    await _refresh(hass, coordinator)
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None

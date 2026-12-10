"""NAS-Alarme: Event nas_owl_alarm, HA-Benachrichtigung, Push an Notify-Dienst, Entprellung, Erreichbarkeit.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.util import dt as dt_util

from custom_components.nas_owl.api import CannotConnect

from .common import MockConfigEntry, async_capture_events, entity_id, load_status

EVENT = "nas_owl_alarm"


@pytest.fixture
def notifications():
    created, dismissed = [], []
    with (
        patch(
            "custom_components.nas_owl.alarms.persistent_notification.async_create",
            side_effect=lambda hass, message, title=None, notification_id=None: created.append((notification_id, title, message)),
        ),
        patch(
            "custom_components.nas_owl.alarms.persistent_notification.async_dismiss",
            side_effect=lambda hass, notification_id: dismissed.append(notification_id),
        ),
    ):
        yield created


async def _setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


async def _refresh(hass, coordinator):
    await coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_degraded_raises_and_clears(hass, mock_fetch, config_entry, notifications):
    events = async_capture_events(hass, EVENT)
    mock_fetch.return_value = load_status("02-degraded-faulty", generated_at=1000)
    coordinator = await _setup(hass, config_entry)
    on = {e.data["key"] for e in events if e.data["state"] == "on"}
    assert {"raid_failure:md1", "member_fault:md1/sdb2"} <= on
    first = next(e for e in events if e.data["key"] == "raid_failure:md1")
    assert first.data["severity"] == "critical" and first.data["array"] == "md1"
    assert first.data["device_id"] and first.data["nas"] == "MyCloudEX2Ultra"
    assert any("md1" in (title or "") for _, title, _ in notifications)
    alarms = hass.states.get(entity_id(hass, "sensor", "alarms"))
    assert int(alarms.state) >= 4
    assert alarms.attributes["alarms"][0]["severity"] == "critical"

    events.clear()
    mock_fetch.return_value = load_status("01-healthy", generated_at=2000)
    await _refresh(hass, coordinator)
    off = {e.data["key"] for e in events if e.data["state"] == "off"}
    assert "raid_failure:md1" in off
    assert hass.states.get(entity_id(hass, "sensor", "alarms")).state == "0"


async def test_no_duplicate_events_for_unchanged_alarm(hass, mock_fetch, config_entry, notifications):
    events = async_capture_events(hass, EVENT)
    mock_fetch.return_value = load_status("02-degraded-faulty", generated_at=1000)
    coordinator = await _setup(hass, config_entry)
    count = len(events)
    mock_fetch.return_value = load_status("02-degraded-faulty", generated_at=2000)
    await _refresh(hass, coordinator)
    assert len(events) == count


async def test_rebuild_progress_updates_notification_without_push(hass, mock_fetch, config_entry, notifications):
    calls = []

    async def _notify(call):
        calls.append(call.data)

    hass.services.async_register("notify", "test_phone", _notify)
    hass.config_entries.async_update_entry(config_entry, options={**config_entry.options, "notify_targets": "notify.test_phone"})
    mock_fetch.return_value = load_status("03-recovery-delayed", generated_at=1000)
    coordinator = await _setup(hass, config_entry)
    pushes = len(calls)
    assert pushes == 2  # md1 und md0 im Wiederaufbau (Stufe warning)
    assert "17.3" in calls[0]["message"] or "17.3" in calls[1]["message"]
    raw = load_status("03-recovery-delayed", generated_at=2000)
    raw["arrays"][0]["progress_pct"] = 25.0
    mock_fetch.return_value = raw
    await _refresh(hass, coordinator)
    await hass.async_block_till_done()
    assert len(calls) == pushes  # nur die Benachrichtigung in HA wird aufgefrischt
    assert any("25.0" in message for _, _, message in notifications)


async def test_min_severity_filters_push(hass, mock_fetch, config_entry, notifications):
    calls = []

    async def _notify(call):
        calls.append(call.data)

    hass.services.async_register("notify", "test_phone", _notify)
    hass.config_entries.async_update_entry(
        config_entry,
        options={**config_entry.options, "notify_targets": "notify.test_phone", "notify_min_severity": "critical"},
    )
    mock_fetch.return_value = load_status("03-recovery-delayed", generated_at=1000)
    await _setup(hass, config_entry)
    await hass.async_block_till_done()
    assert calls == []


async def test_volume_full_needs_two_samples(hass, mock_fetch, config_entry, notifications):
    events = async_capture_events(hass, EVENT)
    raw = load_status("01-healthy", generated_at=1000)
    raw["volumes"][0].update(used_kib=950, avail_kib=50)
    mock_fetch.return_value = raw
    coordinator = await _setup(hass, config_entry)
    assert not [e for e in events if e.data["alarm"] == "volume_full"]
    raw = dict(raw, generated_at=2000)
    mock_fetch.return_value = raw
    await _refresh(hass, coordinator)
    assert [e for e in events if e.data["alarm"] == "volume_full" and e.data["state"] == "on"]


async def test_unreachable_after_minutes(hass, mock_fetch, config_entry, notifications):
    events = async_capture_events(hass, EVENT)
    coordinator = await _setup(hass, config_entry)
    mock_fetch.side_effect = CannotConnect("aus")
    await _refresh(hass, coordinator)
    assert not [e for e in events if e.data["alarm"] == "app_unreachable"]
    coordinator.failing_since = dt_util.utcnow() - timedelta(minutes=16)
    coordinator.alarms._on_tick()
    await hass.async_block_till_done()
    assert [e for e in events if e.data["alarm"] == "app_unreachable" and e.data["state"] == "on"]
    mock_fetch.side_effect = None
    mock_fetch.return_value = load_status("01-healthy", generated_at=9000)
    await _refresh(hass, coordinator)
    assert [e for e in events if e.data["alarm"] == "app_unreachable" and e.data["state"] == "off"]


async def test_active_alarms_survive_restart_without_new_push(hass, mock_fetch, config_entry, notifications):
    calls = []

    async def _notify(call):
        calls.append(call.data)

    hass.services.async_register("notify", "test_phone", _notify)
    hass.config_entries.async_update_entry(config_entry, options={**config_entry.options, "notify_targets": "notify.test_phone"})
    mock_fetch.return_value = load_status("02-degraded-faulty", generated_at=1000)
    await _setup(hass, config_entry)
    await hass.async_block_till_done()
    first = len(calls)
    assert first > 0
    await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    await _setup(hass, config_entry)
    await hass.async_block_till_done()
    assert len(calls) == first


async def test_script_target_gets_fields(hass, mock_fetch, notifications):
    calls = []

    async def _script(call):
        calls.append(call.data)

    hass.services.async_register("script", "benachrichtigung", _script)
    entry = MockConfigEntry(
        domain="nas_owl",
        title="NAS",
        unique_id="0f1e2d3c-4b5a-4987-8a6b-5c4d3e2f1a00",
        data={"host": "192.168.1.20", "port": 80},
        options={"disk_source": "app", "notify_targets": "script.benachrichtigung"},
    )
    entry.add_to_hass(hass)
    mock_fetch.return_value = load_status("02-degraded-faulty", generated_at=1000)
    await _setup(hass, entry)
    await hass.async_block_till_done()
    assert calls and {"title", "message", "severity", "alarm", "state", "nas"} <= set(calls[0])

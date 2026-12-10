"""Texte der Alarme (de/en): jede Art hat Titel und Text, mit NAS-Namen, auch fuer 'behoben'.

SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import pytest
from core_loader import alarm_rules

A = alarm_rules.Alarm

SAMPLES = [
    A("raid_failure:md1", "raid_failure", "critical", "md1", {"array": "md1", "status": "degraded", "role": "data", "mdstat_status": "U_"}),
    A("raid_failure:md2", "raid_failure", "critical", "md2", {"array": "md2", "status": "missing"}),
    A("raid_rebuild:md1", "raid_rebuild", "warning", "md1", {"array": "md1", "status": "rebuilding", "progress": 17.3, "remaining_s": 20544}),
    A("raid_rebuild:md0", "raid_rebuild", "warning", "md0", {"array": "md0", "status": "rebuild_delayed", "progress": None}),
    A("member_fault:md1/sdb2", "member_fault", "critical", "md1/sdb2", {"array": "md1", "dev": "sdb2", "disk": "sdb", "member_state": "faulty"}),
    A("member_errors:md1/sdb2", "member_errors", "warning", "md1/sdb2", {"array": "md1", "dev": "sdb2", "errors": 3, "bad_blocks": 2}),
    A("mismatch:md1", "mismatch", "warning", "md1", {"array": "md1", "mismatch_cnt": 128}),
    A("volume_full:hd_a2", "volume_full", "warning", "hd_a2", {"volume": "HD_a2", "mount": "/mnt/HD/HD_a2", "used_pct": 91.2, "threshold": 90, "avail_kib": 350000000}),
    A("disk_smart_failed:sda", "disk_smart_failed", "critical", "sda", {"disk": "sda", "model": "WDC WD40EFAX"}),
    A("disk_smart_warning:sda", "disk_smart_warning", "warning", "sda", {"disk": "sda", "current_pending_sector_count": 8}),
    A("disk_temperature:sda", "disk_temperature", "warning", "sda", {"disk": "sda", "temperature": 56, "threshold": 55}),
    A("agent_down", "agent_down", "warning", "", {}),
    A("app_unreachable", "app_unreachable", "critical", "", {"minutes": 15, "reason": "app_not_found"}),
    A("nas_restart", "nas_restart", "info", "", {"uptime_s": 300}),
]


@pytest.mark.parametrize("alarm", SAMPLES, ids=lambda a: a.key)
@pytest.mark.parametrize("lang", ["de", "en-GB"])
@pytest.mark.parametrize("resolved", [False, True])
def test_render(alarm, lang, resolved):
    title, message = alarm_rules.render(alarm, lang=lang, nas="MyCloudEX2Ultra", resolved=resolved)
    assert title.startswith("MyCloudEX2Ultra")
    assert message and "None" not in message and "{" not in message


def test_specific_texts():
    rebuild = SAMPLES[2]
    _, de = alarm_rules.render(rebuild, lang="de", nas="NAS")
    assert "17.3 %" in de and "5 h 42 min" in de
    title, _ = alarm_rules.render(SAMPLES[0], lang="de", nas="NAS")
    assert title == "NAS: RAID md1 beeinträchtigt (eine Platte fehlt oder ist ausgefallen)"
    title, _ = alarm_rules.render(SAMPLES[-2], lang="de", nas="NAS", resolved=True)
    assert title == "NAS: NAS-App wieder erreichbar"
    _, vol = alarm_rules.render(SAMPLES[7], lang="en", nas="NAS")
    assert "333.8 GiB" in vol


def test_severity_rank():
    assert alarm_rules.severity_rank("info") < alarm_rules.severity_rank("warning") < alarm_rules.severity_rank("critical")
    assert alarm_rules.severity_rank("nonsense") == 0


def test_every_kind_has_debounce_or_is_one_shot():
    kinds = {a.kind for a in SAMPLES} - {"nas_restart"}
    assert kinds <= set(alarm_rules.DEBOUNCE)

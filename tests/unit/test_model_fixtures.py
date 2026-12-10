"""Parser der Integration mit den md-Fixtures (Herkunft: tests/README.md).

Kette: tests/fixtures/md/<fall>/ (proc, sys) -> NAS-Sammler unter BusyBox (nas-app/tests) -> expected.json
-> hier: parse_status() und Alarmregeln. Die BusyBox-Tests stellen sicher, dass der Sammler genau expected.json
liefert; diese Tests pruefen, was die Integration daraus macht.
SPDX-License-Identifier: MIT
"""

from __future__ import annotations

import hashlib
from datetime import UTC
from pathlib import Path

import pytest
from core_loader import FIXTURES, alarm_rules, const, load_expected, model

CASES = sorted(p.name for p in (FIXTURES / "md").iterdir() if (p / "expected.json").is_file())


def parse(case: str):
    return model.parse_status(load_expected(case))


def alarms(case: str, **kwargs):
    return alarm_rules.evaluate(parse(case), **kwargs)


def test_all_fixtures_have_expected_json():
    assert len(CASES) == 14, CASES


@pytest.mark.parametrize("case", CASES)
def test_every_fixture_parses(case):
    status = parse(case)
    assert status.schema == 1
    assert status.app_name == "nas_owl"
    assert status.app_version == const.NAS_APP_VERSION
    assert status.id == "0f1e2d3c-4b5a-4987-8a6b-5c4d3e2f1a00"
    assert status.uptime_s == 12345
    assert status.interval_s in (60, 300)
    for array in status.arrays:
        assert array.status in model.ARRAY_STATUSES
        assert array.role in ("data", "swap", "system")


def test_01_healthy():
    s = parse("01-healthy")
    md1, md0 = s.array("md1"), s.array("md0")
    assert (md1.status, md1.role, md1.mount, md1.level, md1.mdstat_status) == ("ok", "data", "/mnt/HD/HD_a2", "raid1", "UU")
    assert md0.role == "swap" and md0.status == "ok"
    assert md1.progress is None and md1.remaining_s is None
    assert [m.symbol for m in md1.members] == ["U", "U"]
    # desc_nr ist nicht der Slot (sdb2[2] steckt in Slot 1)
    sdb2 = next(m for m in md1.members if m.dev == "sdb2")
    assert (sdb2.desc_nr, sdb2.slot) == (2, "1")
    vol = s.volumes[0]
    assert (vol.key, vol.name, vol.md) == ("hd_a2", "HD_a2", "md1")
    assert vol.used_pct == pytest.approx(32.1, abs=0.05)
    assert s.interval_s == 300
    assert alarms("01-healthy") == {}


def test_02_degraded_faulty():
    s = parse("02-degraded-faulty")
    md1 = s.array("md1")
    assert md1.status == "degraded" and md1.degraded == 1 and md1.mdstat_status == "U_"
    bad = md1.faulty_members
    assert [m.dev for m in bad] == ["sdb2"]
    assert bad[0].symbol == "F" and bad[0].errors == 12
    found = alarms("02-degraded-faulty")
    assert set(found) == {"raid_failure:md1", "raid_failure:md0", "member_fault:md1/sdb2", "member_fault:md0/sdb1"}
    assert all(a.severity == "critical" for a in found.values())


def test_03_rebuild_and_delayed():
    s = parse("03-recovery-delayed")
    md1, md0 = s.array("md1"), s.array("md0")
    assert md1.status == "rebuilding" and md1.running
    assert md1.progress == 17.3
    assert md1.remaining_s == 20544  # finish=342.4min
    assert md1.speed == 157120
    rebuilding = next(m for m in md1.members if m.dev == "sdb2")
    assert rebuilding.rebuilding and rebuilding.symbol == "R"
    assert md0.status == "rebuild_delayed" and md0.delayed
    assert md0.progress is None and md0.remaining_s is None
    assert s.interval_s == 60
    found = alarms("03-recovery-delayed")
    assert set(found) == {"raid_rebuild:md1", "raid_rebuild:md0"}
    assert found["raid_rebuild:md1"].data["progress"] == 17.3


def test_04_check():
    s = parse("04-check")
    md1 = s.array("md1")
    assert md1.status == "checking" and md1.progress == 8.6 and md1.remaining_s == 23340
    assert alarms("04-check") == {}


def test_05_repair_shows_as_resync_in_mdstat():
    md1 = parse("05-repair").array("md1")
    assert md1.status == "repairing"
    assert md1.progress_label == "resync"  # mdstat zeigt repair als resync
    assert md1.sync_action == "repair"
    assert md1.mismatch_cnt == 128
    # waehrend der Reparatur kein Abweichungs-Alarm (nur im Leerlauf nach check/repair)
    assert "mismatch:md1" not in alarms("05-repair")


def test_06_inactive_and_auto_read_only():
    s = parse("06-inactive")
    md1, md0 = s.array("md1"), s.array("md0")
    assert md1.status == "inactive" and md1.role == "system" and md1.level is None
    assert md1.members[0].flags == "S" and md1.members[0].symbol == "S"
    assert md0.status == "resync_pending" and md0.read_only is True and md0.pending
    assert s.volumes == ()
    found = alarms("06-inactive")
    assert set(found) == {"raid_failure:md1"}
    assert found["raid_failure:md1"].data["status"] == "inactive"


def test_07_jbod_without_md():
    s = parse("07-jbod")
    assert [a.name for a in s.arrays] == ["md0"]
    assert s.data_arrays == []
    assert [(v.name, v.device, v.md) for v in s.volumes] == [("HD_a2", "/dev/sda2", None), ("HD_b2", "/dev/sdb2", None)]
    assert alarms("07-jbod") == {}


def test_08_dmcrypt_maps_to_md_and_bad_blocks_warn():
    s = parse("08-dmcrypt")
    assert s.volumes[0].device == "/dev/mapper/vol1" and s.volumes[0].md == "md1"
    assert s.array("md1").role == "data"
    found = alarms("08-dmcrypt")
    assert set(found) == {"member_errors:md1/sdb2"}
    assert found["member_errors:md1/sdb2"].severity == "warning"
    assert found["member_errors:md1/sdb2"].data["bad_blocks"] == 2


def test_09_sysfs_fallback_and_raid0():
    s = parse("09-sysfs-fallback-raid0")
    md1, md2 = s.array("md1"), s.array("md2")
    assert md1.progress_source == "sysfs" and md1.progress_pct is None
    assert md1.progress == 50.0
    assert md1.remaining_s == 19514  # (7805644528 - 3902822264) / 2 / 100000
    assert md2.level == "raid0" and md2.redundant is False and md2.status == "ok"
    assert s.volume("hd_c2").used_pct is None


def test_10_ex2ultra_serial_hash_matches_shell():
    s = parse("10-ex2ultra")
    assert s.model == "MyCloudEX2Ultra"
    assert s.array("md0").role == "system"  # auf der EX2 Ultra nicht in /proc/swaps
    sda, sdb = s.disk("sda"), s.disk("sdb")
    # gleiche Berechnung wie in collect.sh (printf 'nas_owl:%s' | sha256sum, erste 16 Zeichen)
    assert sda.serial_hash == hashlib.sha256(b"nas_owl:WD-WX12D1234567").hexdigest()[:16]
    assert sda.serial_hash == model.serial_hash("  WD-WX12D1234567 ")
    assert sdb.serial_hash == model.serial_hash("WD-WX22D7654321")
    assert (sda.serial_tail, sdb.serial_tail) == ("4567", "4321")
    assert sda.model == "WDC WD40EFAX-68J" and sda.reads == 12345
    assert sda.last_io_uptime_s is None and sda.smart is None
    assert s.smart_source == "off" and s.agent.autostart is False


def test_11_progress_100():
    md1 = parse("11-progress-100").array("md1")
    assert md1.status == "resyncing" and md1.progress == 100.0 and md1.remaining_s == 0


def test_12_hostile_values_are_neutralised():
    s = parse("12-hostile")
    assert s.model is None
    assert [a.name for a in s.arrays] == ["md1"]  # md9" verworfen
    md1 = s.array("md1")
    assert md1.level == "?" and md1.array_state == "?"
    assert [m.dev for m in md1.members] == ["sda2", "sdb2"]  # sd"c2 verworfen
    assert s.volumes == ()  # Mountpunkt mit \040 -> "?" -> ignoriert


def test_13_no_mdstat():
    s = parse("13-no-mdstat")
    assert s.arrays == () and len(s.volumes) == 1 and [d.name for d in s.disks] == ["sda"]


def test_14_raid5_desc_nr_not_slot():
    md1 = parse("14-raid5").array("md1")
    assert md1.level == "raid5" and md1.raid_disks == 4 and md1.mdstat_status == "UUUU"
    assert {m.dev: (m.desc_nr, m.slot) for m in md1.members}["sdb2"] == (6, "1")


def test_missing_array_is_critical():
    found = alarms("01-healthy", known_arrays={"md1", "md0", "md2"})
    assert set(found) == {"raid_failure:md2"}
    assert found["raid_failure:md2"].data["status"] == "missing"
    assert found["raid_failure:md2"].severity == "critical"


def test_volume_full_thresholds():
    raw = load_expected("01-healthy")
    raw["volumes"][0].update(used_kib=900, avail_kib=100)  # 90 %
    found = alarm_rules.evaluate(model.parse_status(raw), volume_full_pct=90)
    assert found["volume_full:hd_a2"].severity == "warning"
    raw["volumes"][0].update(used_kib=985, avail_kib=15)  # 98.5 %
    found = alarm_rules.evaluate(model.parse_status(raw), volume_full_pct=90)
    assert found["volume_full:hd_a2"].severity == "critical"
    raw["volumes"][0].update(used_kib=890, avail_kib=110)
    assert alarm_rules.evaluate(model.parse_status(raw), volume_full_pct=90) == {}


def _with_smart(**smart):
    raw = load_expected("10-ex2ultra")
    raw["disks"][0]["smart"] = {"state": "active", "checked_uptime_s": 12000, "health": "passed", "temperature": 37, **smart}
    raw["smart_source"] = "app"
    return model.parse_status(raw)


def test_disk_smart_alarms_only_in_app_mode():
    failed = _with_smart(health="failed", reallocated_sector_count=2048)
    assert set(alarm_rules.evaluate(failed, disk_source="app")) == {"disk_smart_failed:sda"}
    assert alarm_rules.evaluate(failed, disk_source="smart_sniffer") == {}
    warn = _with_smart(current_pending_sector_count=8)
    found = alarm_rules.evaluate(warn, disk_source="app")
    assert found["disk_smart_warning:sda"].data["current_pending_sector_count"] == 8
    hot = _with_smart(temperature=56)
    assert set(alarm_rules.evaluate(hot, disk_source="app", disk_temp_max=55)) == {"disk_temperature:sda"}


def test_agent_down_only_with_autostart():
    raw = load_expected("10-ex2ultra")
    raw["agent"] = {"autostart": True, "running": False}
    assert set(alarm_rules.evaluate(model.parse_status(raw))) == {"agent_down"}
    raw["agent"] = {"autostart": False, "running": False}
    assert alarm_rules.evaluate(model.parse_status(raw)) == {}


def test_mismatch_after_check():
    raw = load_expected("01-healthy")
    raw["arrays"][0].update(mismatch_cnt=256, last_sync_action="check", sync_action="idle")
    found = alarm_rules.evaluate(model.parse_status(raw))
    assert found["mismatch:md1"].data["mismatch_cnt"] == 256
    raw["arrays"][0]["role"] = "swap"
    assert alarm_rules.evaluate(model.parse_status(raw)) == {}


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.update(schema="1"),
        lambda r: r.pop("schema"),
        lambda r: r.update(arrays={"md1": {}}),
    ],
)
def test_invalid_top_level_raises(mutate):
    raw = load_expected("01-healthy")
    mutate(raw)
    with pytest.raises(model.InvalidStatusError):
        model.parse_status(raw)


def test_tolerant_to_wrong_types_and_unknown_fields():
    raw = load_expected("03-recovery-delayed")
    raw["new_top_level_field"] = {"x": 1}
    raw["arrays"][0].update(progress_pct="17.3", eta_s=-5, status="exploded", degraded=True, extra=[1, 2])
    raw["arrays"].append({"name": "not-md"})
    raw["arrays"].append("garbage")
    raw["interval_s"] = 5
    s = model.parse_status(raw)
    md1 = s.array("md1")
    assert md1.progress_pct is None and md1.eta_s is None and md1.degraded is None
    assert md1.status == "unknown"
    assert [a.name for a in s.arrays] == ["md1", "md0"]
    assert s.interval_s == 300  # unplausibel -> Standard


def test_status_missing_from_nas_is_not_trusted():
    raw = load_expected("01-healthy")
    raw["arrays"][0]["status"] = "missing"
    assert model.parse_status(raw).array("md1").status == "unknown"


def test_unknown_status_alarm_is_warning():
    raw = load_expected("01-healthy")
    raw["arrays"][0]["status"] = "unknown"
    found = alarm_rules.evaluate(model.parse_status(raw))
    assert found["raid_failure:md1"].severity == "warning"


def test_slugify_key():
    assert model.slugify_key("/mnt/HD/HD_a2") == "hd_a2"
    assert model.slugify_key("/mnt/HD/HD b2/") == "hd_b2"
    assert model.slugify_key("///") == "volume"


def test_fixture_dir_is_shared_with_shell_tests():
    # Die BusyBox-Tests lesen dieselben Ordner (nas-app/tests/run_tests.sh: FX=/fx/md)
    runner = (Path(__file__).resolve().parents[2] / "nas-app" / "tests" / "run_tests.sh").read_text()
    assert "FX=/fx/md" in runner and "expected.json" in runner


SS_DEVICES = [
    ("dev-a", "WD-WX12D1234567", "WDC WD40EFAX-68JH4N1"),
    ("dev-b", "WD-WX22D7654321", "WDC WD40EFAX-68JH4N1"),
    ("dev-x", "S3Z9NB0K123456A", "Samsung SSD 860 EVO"),
]


def test_match_smart_sniffer_by_hash():
    s = parse("10-ex2ultra")
    assert model.match_smart_sniffer(s.disks, SS_DEVICES) == {"sda": "dev-a", "sdb": "dev-b"}


def test_match_smart_sniffer_by_tail_without_hash():
    # wie auf der WD-Firmware ohne sha256sum: nur die letzten 4 Zeichen, Modell auf 16 Zeichen gekuerzt
    raw = load_expected("10-ex2ultra")
    for disk in raw["disks"]:
        disk["serial_hash"] = None
    s = model.parse_status(raw)
    assert model.match_smart_sniffer(s.disks, SS_DEVICES) == {"sda": "dev-a", "sdb": "dev-b"}


def test_match_smart_sniffer_needs_unique_and_matching_model():
    raw = load_expected("10-ex2ultra")
    for disk in raw["disks"]:
        disk["serial_hash"] = None
    s = model.parse_status(raw)
    # zwei Geraete mit gleichen letzten 4 Zeichen: keine Zuordnung fuer sda
    twins = SS_DEVICES + [("dev-c", "OTHER-0004567", "WDC WD40EFAX-68JH4N1")]
    assert model.match_smart_sniffer(s.disks, twins) == {"sdb": "dev-b"}
    # falsches Modell: keine Zuordnung
    other_model = [("dev-a", "WD-WX12D1234567", "ST4000VN008-2DR166")]
    assert model.match_smart_sniffer(s.disks, other_model) == {}
    # gleiche Endung bei zwei eigenen Platten: keine Zuordnung
    raw["disks"][1]["serial_tail"] = "4567"
    assert model.match_smart_sniffer(model.parse_status(raw).disks, SS_DEVICES) == {}


def test_serial_tail_validation():
    raw = load_expected("10-ex2ultra")
    raw["disks"][0]["serial_tail"] = "x7k2"
    raw["disks"][1]["serial_tail"] = "X-K2"
    s = model.parse_status(raw)
    assert (s.disk("sda").serial_tail, s.disk("sdb").serial_tail) == ("X7K2", None)


def test_resolve_seen_at_after_ha_restart():
    from datetime import datetime, timedelta

    t0 = datetime(2026, 11, 20, 12, 0, 0, tzinfo=UTC)
    # Unveraenderte status.json direkt nach HA-Neustart: behaelt den alten Zeitpunkt
    assert model.resolve_seen_at(
        now=t0 + timedelta(seconds=114),
        key=(1000, 50000),
        uptime_s=50000,
        interval_s=300,
        last_key=(1000, 50000),
        last_seen_at=t0,
        previous_uptime_s=50000,
        restored=True,
    ) == t0
    # Neuer Stand waehrend HA-Neustart: ueber uptime_s verankert statt auf HA-Startzeit geschoben
    assert model.resolve_seen_at(
        now=t0 + timedelta(seconds=360),
        key=(1300, 50300),
        uptime_s=50300,
        interval_s=300,
        last_key=(1000, 50000),
        last_seen_at=t0,
        previous_uptime_s=50000,
        restored=True,
    ) == t0 + timedelta(seconds=300)
    # NAS-Neustart (uptime kleiner): neuer Zeitpunkt now
    later = t0 + timedelta(seconds=400)
    assert model.resolve_seen_at(
        now=later,
        key=(1400, 120),
        uptime_s=120,
        interval_s=300,
        last_key=(1000, 50000),
        last_seen_at=t0,
        previous_uptime_s=50000,
        restored=True,
    ) == later
    # Normaler laufender Betrieb (restored=False): neuer Stand bekommt now
    live = t0 + timedelta(seconds=310)
    assert model.resolve_seen_at(
        now=live,
        key=(1300, 50300),
        uptime_s=50300,
        interval_s=300,
        last_key=(1000, 50000),
        last_seen_at=t0,
        previous_uptime_s=50000,
        restored=False,
    ) == live
    # Gespeicherter Zeitpunkt in der Zukunft (Uhrsprung): auf now begrenzen
    earlier = t0 - timedelta(seconds=30)
    assert model.resolve_seen_at(
        now=earlier,
        key=(1000, 50000),
        uptime_s=50000,
        interval_s=300,
        last_key=(1000, 50000),
        last_seen_at=t0,
        previous_uptime_s=50000,
        restored=True,
    ) == earlier

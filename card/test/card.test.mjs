// Tests der Hilfsfunktionen der Karte (ohne Browser): node --test card/test/
// SPDX-License-Identifier: MIT
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  collectEntities,
  memberPills,
  relTime,
  duration,
  overallState,
  statusClass,
  smartSnifferEntities,
  diskModel,
  esc,
  lang,
  NasOwlCard,
} from "../../custom_components/nas_owl/frontend/nas-owl-card.js";

function fakeHass(language = "de") {
  const entities = {};
  const states = {};
  const add = (id, platform, device, tk, state, attributes = {}) => {
    entities[id] = { entity_id: id, platform, device_id: device, translation_key: tk };
    states[id] = { entity_id: id, state, attributes, last_updated: "2026-11-09T10:00:00Z" };
  };
  add("binary_sensor.nas_raid_problem", "nas_owl", "dev1", "problem", "on");
  add("binary_sensor.nas_app_erreichbar", "nas_owl", "dev1", "reachable", "on");
  add("sensor.nas_aktive_alarme", "nas_owl", "dev1", "alarms", "1", {
    alarms: [{ key: "raid_rebuild:md1", severity: "warning", title: "<b>x</b>", message: "m" }],
  });
  add("sensor.nas_raid_md1", "nas_owl", "dev1", "array_status", "rebuilding", {
    array: "md1",
    role: "data",
    level: "raid1",
    mount: "/mnt/HD/HD_a2",
    raid_disks: 2,
    members: [
      { dev: "sdb2", disk: "sdb", slot: "1", symbol: "R" },
      { dev: "sda2", disk: "sda", slot: "0", symbol: "U" },
    ],
  });
  add("sensor.nas_raid_md1_fortschritt", "nas_owl", "dev1", "array_progress", "17.3", { array: "md1" });
  add("sensor.nas_raid_md0", "nas_owl", "dev1", "array_status", "ok", { array: "md0", role: "system", raid_disks: 2, members: [] });
  add("sensor.nas_hd_a2_belegt", "nas_owl", "dev1", "volume_used_pct", "32.1", { volume: "hd_a2" });
  add("sensor.nas_sda_zuletzt_aktiv", "nas_owl", "dev1", "disk_last_active", "2026-11-09T09:00:00Z", {
    disk: "sda",
    smart_sniffer_device_id: "ss1",
  });
  add("sensor.other", "other", "dev1", "array_status", "ok", { array: "mdX" });
  add("sensor.ss_temp", "smart_sniffer", "ss1", null, "37", { device_class: "temperature" });
  add("binary_sensor.ss_attention", "smart_sniffer", "ss1", "attention", "off", { device_class: "problem" });
  add("binary_sensor.ss_health", "smart_sniffer", "ss1", "health", "off", { device_class: "problem" });
  return { entities, states, locale: { language }, language };
}

test("collectEntities gruppiert nach Array, Volume und Platte, nur eigene Plattform", () => {
  const ents = collectEntities(fakeHass(), "dev1");
  assert.deepEqual(Object.keys(ents.arrays).sort(), ["md0", "md1"]);
  assert.equal(ents.arrays.md1.status, "sensor.nas_raid_md1");
  assert.equal(ents.arrays.md1.progress, "sensor.nas_raid_md1_fortschritt");
  assert.equal(ents.volumes.hd_a2.used_pct, "sensor.nas_hd_a2_belegt");
  assert.equal(ents.disks.sda.last_active, "sensor.nas_sda_zuletzt_aktiv");
  assert.equal(ents.device.problem, "binary_sensor.nas_raid_problem");
  assert.equal(ents.arrays.mdX, undefined);
  assert.deepEqual(collectEntities(fakeHass(), "andere"), { device: {}, arrays: {}, volumes: {}, disks: {} });
});

test("memberPills sortiert nach Slot und ergaenzt fehlende Platten", () => {
  const pills = memberPills({ raid_disks: 2, members: [{ dev: "sdb2", slot: "1", symbol: "R" }, { dev: "sda2", slot: "0", symbol: "U" }] });
  assert.deepEqual(pills.map((p) => `${p.dev}:${p.symbol}`), ["sda2:U", "sdb2:R"]);
  const degraded = memberPills({ raid_disks: 2, members: [{ dev: "sda2", slot: "0", symbol: "U" }, { dev: "sdb2", slot: "none", symbol: "F" }] });
  assert.deepEqual(degraded.map((p) => `${p.dev}:${p.symbol}`), ["sda2:U", "–:_", "sdb2:F"]);
  assert.deepEqual(memberPills({}), []);
});

test("relTime und duration (de/en)", () => {
  const de = { locale: { language: "de" } };
  const en = { locale: { language: "en-GB" } };
  const now = Date.parse("2026-11-09T10:00:00Z");
  assert.equal(relTime("2026-11-09T09:59:30Z", now, de), "gerade eben");
  assert.equal(relTime("2026-11-09T09:45:00Z", now, de), "vor 15 min");
  assert.equal(relTime("2026-11-09T07:00:00Z", now, en), "3 h ago");
  assert.equal(relTime("2026-11-05T10:00:00Z", now, de), "vor 4 Tagen");
  assert.equal(relTime("kaputt", now, de), "unbekannt");
  assert.equal(duration(20544, de), "5 h 42 min");
  assert.equal(duration(59, en), "0 min");
  assert.equal(lang({ language: "de-DE" }), "de");
  assert.equal(lang(undefined), "en");
});

test("overallState: unerreichbar vor Problem vor OK", () => {
  const hass = fakeHass();
  const ents = collectEntities(hass, "dev1");
  assert.equal(overallState(hass, ents), "problem");
  hass.states["binary_sensor.nas_app_erreichbar"].state = "off";
  assert.equal(overallState(hass, ents), "unreachable");
  hass.states["binary_sensor.nas_app_erreichbar"].state = "on";
  hass.states["binary_sensor.nas_raid_problem"].state = "off";
  assert.equal(overallState(hass, ents), "ok");
  hass.states["binary_sensor.nas_raid_problem"].state = "unavailable";
  assert.equal(overallState(hass, ents), "loading");
});

test("statusClass", () => {
  assert.equal(statusClass("ok"), "ok");
  assert.equal(statusClass("degraded"), "bad");
  assert.equal(statusClass("missing"), "bad");
  assert.equal(statusClass("rebuilding"), "warn");
  assert.equal(statusClass("checking"), "warn");
});

test("smartSnifferEntities findet Temperatur und Health (bevorzugt health vor attention)", () => {
  const ss = smartSnifferEntities(fakeHass(), "ss1");
  assert.equal(ss.temperature, "sensor.ss_temp");
  assert.equal(ss.health, "binary_sensor.ss_health");
});

test("diskModel: voller Name von SMART Sniffer nur, wenn er zum gekuerzten passt", () => {
  assert.equal(diskModel("WDC WD40EFAX-68J", "WDC WD40EFAX-68JH4N1"), "WDC WD40EFAX-68JH4N1");
  assert.equal(diskModel("wdc wd40efax-68j ", "WDC WD40EFAX-68JH4N1"), "WDC WD40EFAX-68JH4N1");
  assert.equal(diskModel("WDC WD40EFAX-68J", "ST4000VN008-2DR166"), "WDC WD40EFAX-68J");
  assert.equal(diskModel("WDC WD40EFAX-68J", null), "WDC WD40EFAX-68J");
  assert.equal(diskModel(null, "WDC WD40EFAX-68JH4N1"), "WDC WD40EFAX-68JH4N1");
  assert.equal(diskModel(undefined, undefined), "");
});

test("esc entschaerft HTML", () => {
  assert.equal(esc('<img src=x onerror="a">'), "&lt;img src=x onerror=&quot;a&quot;&gt;");
  assert.equal(esc(null), "");
});

test("Editor-Schema und Stub-Konfiguration", () => {
  const form = NasOwlCard.getConfigForm();
  assert.equal(form.schema[0].name, "device_id");
  assert.deepEqual(form.schema[0].selector.device.filter, [{ integration: "nas_owl" }]);
  assert.equal(form.computeLabel({ name: "show_disks" }, {}, { language: "de" }), "Platten zeigen");
  assert.equal(NasOwlCard.getStubConfig(fakeHass()).device_id, "dev1");
  assert.equal(NasOwlCard.getStubConfig({ entities: {} }).device_id, "");
});

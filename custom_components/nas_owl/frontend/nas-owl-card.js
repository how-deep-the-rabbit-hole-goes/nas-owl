/*
 * NAS Owl card (custom:nas-owl-card) - RAID, volumes, disks and alarms of a WD My Cloud (OS 5) in Home Assistant.
 * Ships with the NAS Owl integration (domain nas_owl). Plain ES module, no build step, no third-party code.
 * Unofficial community project, not affiliated with Western Digital.
 * SPDX-License-Identifier: MIT
 */

export const CARD_VERSION = "2.0.0";
export const DOMAIN = "nas_owl";
export const SMART_SNIFFER = "smart_sniffer";

const TEXT = {
  de: {
    ok: "In Ordnung",
    problem: "Problem",
    unreachable: "Nicht erreichbar",
    loading: "Warte auf Daten …",
    no_device: "Bitte im Editor eine NAS (Gerät der Integration NAS Owl) wählen.",
    data_age: "Stand",
    alarms: "Alarme",
    volumes: "Volumes",
    disks: "Platten",
    system: "System",
    swap: "Swap",
    data: "Daten",
    finish: "fertig um",
    left: "noch",
    free: "frei",
    temp: "Temperatur",
    smart_ok: "SMART OK",
    smart_bad: "SMART-Warnung",
    active_now: "aktiv",
    idle_since: "inaktiv seit",
    unknown: "unbekannt",
    missing_disk: "fehlt",
    source_ss: "Werte: SMART Sniffer",
    source_app: "Werte: NAS-App",
    no_ss_match: "SMART Sniffer: keine Zuordnung",
    just_now: "gerade eben",
    ago_min: (n) => `vor ${n} min`,
    ago_h: (n) => `vor ${n} h`,
    ago_d: (n) => `vor ${n} ${n === 1 ? "Tag" : "Tagen"}`,
    for_min: (n) => `${n} min`,
    for_h: (h, m) => `${h} h ${String(m).padStart(2, "0")} min`,
    for_d: (n) => `${n} ${n === 1 ? "Tag" : "Tage"}`,
    member: { U: "synchron", R: "Wiederaufbau", F: "defekt", S: "Ersatz", "?": "unbekannt", _: "fehlt" },
    status: {
      ok: "In Ordnung", degraded: "Beeinträchtigt", rebuilding: "Wiederaufbau", rebuild_delayed: "Wiederaufbau wartet",
      resyncing: "Abgleich", resync_delayed: "Abgleich wartet", resync_pending: "Abgleich ausstehend", checking: "Prüfung",
      repairing: "Reparatur", reshaping: "Umbau", frozen: "Angehalten", inactive: "Inaktiv", failed: "Ausgefallen",
      missing: "Fehlt", unknown: "Unbekannt", unavailable: "Nicht verfügbar",
    },
    label: {
      device_id: "NAS (Gerät NAS Owl)",
      title: "Titel (optional)",
      show_system: "System-Arrays zeigen (md0)",
      show_disks: "Platten zeigen",
      show_volumes: "Volumes zeigen",
      smart_devices: "SMART-Sniffer-Geräte (optional, sonst automatisch)",
    },
  },
  en: {
    ok: "OK",
    problem: "Problem",
    unreachable: "Unreachable",
    loading: "Waiting for data …",
    no_device: "Please choose a NAS (NAS Owl device) in the editor.",
    data_age: "Data",
    alarms: "Alarms",
    volumes: "Volumes",
    disks: "Disks",
    system: "system",
    swap: "swap",
    data: "data",
    finish: "done at",
    left: "left",
    free: "free",
    temp: "Temperature",
    smart_ok: "SMART OK",
    smart_bad: "SMART warning",
    active_now: "active",
    idle_since: "idle for",
    unknown: "unknown",
    missing_disk: "missing",
    source_ss: "Values: SMART Sniffer",
    source_app: "Values: NAS app",
    no_ss_match: "SMART Sniffer: no match",
    just_now: "just now",
    ago_min: (n) => `${n} min ago`,
    ago_h: (n) => `${n} h ago`,
    ago_d: (n) => `${n} ${n === 1 ? "day" : "days"} ago`,
    for_min: (n) => `${n} min`,
    for_h: (h, m) => `${h} h ${String(m).padStart(2, "0")} min`,
    for_d: (n) => `${n} ${n === 1 ? "day" : "days"}`,
    member: { U: "in sync", R: "rebuilding", F: "faulty", S: "spare", "?": "unknown", _: "missing" },
    status: {
      ok: "OK", degraded: "Degraded", rebuilding: "Rebuilding", rebuild_delayed: "Rebuild waiting", resyncing: "Resyncing",
      resync_delayed: "Resync waiting", resync_pending: "Resync pending", checking: "Checking", repairing: "Repairing",
      reshaping: "Reshaping", frozen: "Frozen", inactive: "Inactive", failed: "Failed", missing: "Missing", unknown: "Unknown",
      unavailable: "Unavailable",
    },
    label: {
      device_id: "NAS (NAS Owl device)",
      title: "Title (optional)",
      show_system: "Show system arrays (md0)",
      show_disks: "Show disks",
      show_volumes: "Show volumes",
      smart_devices: "SMART Sniffer devices (optional, otherwise automatic)",
    },
  },
};

export function lang(hass) {
  const l = (hass && (hass.locale?.language || hass.language)) || "en";
  return String(l).toLowerCase().startsWith("de") ? "de" : "en";
}

export function t(hass) {
  return TEXT[lang(hass)];
}

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

const ARRAY_KEYS = {
  array_status: "status",
  array_degraded: "degraded",
  array_progress: "progress",
  array_finish: "finish",
  array_sync_action: "sync_action",
  array_speed: "speed",
  array_mismatch: "mismatch",
};
const VOLUME_KEYS = { volume_used_pct: "used_pct", volume_used: "used", volume_free: "free", volume_size: "size" };
const DISK_KEYS = {
  disk_last_active: "last_active",
  disk_reads: "reads",
  disk_writes: "writes",
  disk_temperature: "temperature",
  disk_power_on_hours: "power_on_hours",
  disk_reallocated: "reallocated",
  disk_pending: "pending",
  disk_uncorrectable: "uncorrectable",
  disk_health: "health",
};
const DEVICE_KEYS = { problem: "problem", reachable: "reachable", alarms: "alarms", last_update: "last_update", app: "update", agent: "agent" };

/** Collect the entities of one NAS Owl device, grouped by array, volume and disk (uses translation_key). */
export function collectEntities(hass, deviceId) {
  const out = { device: {}, arrays: {}, volumes: {}, disks: {} };
  if (!hass || !hass.entities || !deviceId) return out;
  for (const entry of Object.values(hass.entities)) {
    if (!entry || entry.device_id !== deviceId || entry.platform !== DOMAIN) continue;
    const tk = entry.translation_key;
    const st = hass.states?.[entry.entity_id];
    const attrs = st?.attributes || {};
    if (tk in DEVICE_KEYS) {
      out.device[DEVICE_KEYS[tk]] = entry.entity_id;
    } else if (tk in ARRAY_KEYS && attrs.array) {
      (out.arrays[attrs.array] ||= {})[ARRAY_KEYS[tk]] = entry.entity_id;
    } else if (tk in VOLUME_KEYS && attrs.volume) {
      (out.volumes[attrs.volume] ||= {})[VOLUME_KEYS[tk]] = entry.entity_id;
    } else if (tk in DISK_KEYS && attrs.disk) {
      (out.disks[attrs.disk] ||= {})[DISK_KEYS[tk]] = entry.entity_id;
    }
  }
  return out;
}

/** Member pills for an array: one per slot (sorted), plus "missing" pills up to raid_disks. */
export function memberPills(attrs) {
  const members = Array.isArray(attrs?.members) ? attrs.members : [];
  const withSlot = members
    .filter((m) => m && /^\d+$/.test(String(m.slot ?? "")))
    .sort((a, b) => Number(a.slot) - Number(b.slot));
  const without = members.filter((m) => m && !/^\d+$/.test(String(m.slot ?? "")));
  const pills = withSlot.map((m) => ({ dev: m.dev || "?", symbol: m.symbol || "?", disk: m.disk || null }));
  const disks = Number(attrs?.raid_disks);
  if (Number.isFinite(disks) && disks > pills.length) {
    for (let i = pills.length; i < disks; i += 1) pills.push({ dev: "–", symbol: "_", disk: null });
  }
  for (const m of without) pills.push({ dev: m.dev || "?", symbol: m.symbol || "?", disk: m.disk || null });
  return pills;
}

export function relTime(when, now, hass) {
  const tx = t(hass);
  const ts = when instanceof Date ? when.getTime() : Date.parse(when);
  if (!Number.isFinite(ts)) return tx.unknown;
  const sec = Math.max(0, Math.round(((now instanceof Date ? now.getTime() : now) - ts) / 1000));
  if (sec < 60) return tx.just_now;
  const min = Math.floor(sec / 60);
  if (min < 60) return tx.ago_min(min);
  const h = Math.floor(min / 60);
  if (h < 48) return tx.ago_h(h);
  return tx.ago_d(Math.floor(h / 24));
}

export function duration(seconds, hass) {
  const tx = t(hass);
  if (!Number.isFinite(seconds) || seconds < 0) return tx.unknown;
  const min = Math.floor(seconds / 60);
  if (min < 60) return tx.for_min(min);
  const h = Math.floor(min / 60);
  if (h < 48) return tx.for_h(h, min % 60);
  return tx.for_d(Math.floor(h / 24));
}

/** Overall state for the header chip: "unreachable" | "problem" | "ok" | "loading". */
export function overallState(hass, ents) {
  const reach = hass?.states?.[ents.device.reachable];
  if (reach && reach.state === "off") return "unreachable";
  const prob = hass?.states?.[ents.device.problem];
  if (!prob || prob.state === "unavailable" || prob.state === "unknown") return "loading";
  return prob.state === "on" ? "problem" : "ok";
}

export function statusClass(status) {
  if (status === "ok") return "ok";
  if (["degraded", "inactive", "failed", "missing", "unknown"].includes(status)) return "bad";
  return "warn";
}

/** SMART Sniffer entities of a device: temperature sensor and health (problem) binary sensor. */
export function smartSnifferEntities(hass, deviceId) {
  const out = { temperature: null, health: null };
  if (!hass?.entities || !deviceId) return out;
  for (const entry of Object.values(hass.entities)) {
    if (!entry || entry.device_id !== deviceId || entry.platform !== SMART_SNIFFER) continue;
    const st = hass.states?.[entry.entity_id];
    const dc = st?.attributes?.device_class;
    if (entry.entity_id.startsWith("sensor.") && dc === "temperature" && !out.temperature) out.temperature = entry.entity_id;
    if (entry.entity_id.startsWith("binary_sensor.") && dc === "problem") {
      const tk = String(entry.translation_key || entry.entity_id);
      if (!out.health || tk.includes("health")) out.health = entry.entity_id;
    }
  }
  return out;
}

/**
 * Disk model to show. Linux (sysfs) cuts the model to 16 characters ("WDC WD40EFAX-68J"); a mapped SMART Sniffer
 * device knows the full name. Use it only if it starts with the sysfs text, so a wrong mapping cannot rename a disk.
 */
export function diskModel(sysfsModel, sniffModel) {
  const short = String(sysfsModel || "").trim();
  const full = String(sniffModel || "").trim();
  if (full && (!short || full.toUpperCase().startsWith(short.toUpperCase()))) return full;
  return short;
}

function fmtState(hass, entityId) {
  const st = hass?.states?.[entityId];
  if (!st) return null;
  if (typeof hass.formatEntityState === "function") return hass.formatEntityState(st);
  const unit = st.attributes?.unit_of_measurement;
  return unit ? `${st.state} ${unit}` : st.state;
}

function num(hass, entityId) {
  const st = hass?.states?.[entityId];
  const v = st ? Number(st.state) : NaN;
  return Number.isFinite(v) ? v : null;
}

function fmtTime(hass, iso) {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const sameDay = new Date().toDateString() === d.toDateString();
  const opts = sameDay ? { hour: "2-digit", minute: "2-digit" } : { weekday: "short", hour: "2-digit", minute: "2-digit" };
  try {
    return d.toLocaleString(hass?.locale?.language || hass?.language || undefined, opts);
  } catch (_e) {
    return d.toISOString().slice(11, 16);
  }
}

const STYLE = `
  :host { display: block; }
  ha-card { display: block; padding: 12px 16px 14px; }
  .head { display: flex; align-items: center; gap: 10px; }
  .head .icon { width: 36px; height: 36px; border-radius: 50%; display: grid; place-items: center;
    background: var(--wd-chip-bg, rgba(127,127,127,.12)); font-size: 20px; }
  .head .titles { flex: 1; min-width: 0; }
  .head .name { font-size: 1.1em; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .head .sub { color: var(--secondary-text-color); font-size: .85em; }
  .chip { border-radius: 12px; padding: 2px 10px; font-size: .85em; font-weight: 500; white-space: nowrap; }
  .chip.ok { background: rgba(67,160,71,.15); color: var(--success-color, #43a047); }
  .chip.problem, .chip.unreachable { background: rgba(219,68,55,.15); color: var(--error-color, #db4437); }
  .chip.loading { background: rgba(127,127,127,.15); color: var(--secondary-text-color); }
  .section { margin-top: 12px; }
  .section h4 { margin: 0 0 6px; font-size: .8em; font-weight: 500; text-transform: uppercase; letter-spacing: .04em;
    color: var(--secondary-text-color); }
  .alarm { border-left: 3px solid var(--warning-color, #ffa600); padding: 4px 8px; margin: 4px 0; border-radius: 4px;
    background: rgba(255,166,0,.08); }
  .alarm.critical { border-color: var(--error-color, #db4437); background: rgba(219,68,55,.08); }
  .alarm.info { border-color: var(--info-color, #039be5); background: rgba(3,155,229,.08); }
  .alarm .at { font-weight: 500; }
  .alarm .am { font-size: .85em; color: var(--secondary-text-color); }
  .array { padding: 6px 0; border-top: 1px solid var(--divider-color, rgba(127,127,127,.2)); }
  .array:first-of-type { border-top: none; }
  .row { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
  .row .grow { flex: 1; min-width: 0; }
  .muted { color: var(--secondary-text-color); font-size: .85em; }
  .st { font-weight: 500; }
  .st.ok { color: var(--success-color, #43a047); }
  .st.warn { color: var(--warning-color, #ffa600); }
  .st.bad { color: var(--error-color, #db4437); }
  .pills { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 4px; }
  .pill { font-size: .8em; padding: 1px 8px; border-radius: 10px; border: 1px solid currentColor; }
  .pill.U { color: var(--success-color, #43a047); }
  .pill.R, .pill.S { color: var(--warning-color, #ffa600); }
  .pill.F, .pill._ { color: var(--error-color, #db4437); }
  .pill.\\? { color: var(--secondary-text-color); }
  .bar { height: 8px; border-radius: 4px; background: var(--wd-bar-bg, rgba(127,127,127,.2)); overflow: hidden; margin-top: 4px; }
  .bar > div { height: 100%; background: var(--primary-color); }
  .bar.warn > div { background: var(--warning-color, #ffa600); }
  .bar.bad > div { background: var(--error-color, #db4437); }
  .disk { padding: 4px 0; }
  .disk .dn { font-weight: 500; }
  .ell { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .empty { color: var(--secondary-text-color); padding: 8px 0; }
`;

class NasOwlCard extends (globalThis.HTMLElement || class {}) {
  static getConfigForm() {
    return {
      schema: [
        { name: "device_id", required: true, selector: { device: { filter: [{ integration: DOMAIN }] } } },
        { name: "title", selector: { text: {} } },
        {
          type: "grid",
          name: "",
          schema: [
            { name: "show_system", selector: { boolean: {} } },
            { name: "show_volumes", selector: { boolean: {} } },
            { name: "show_disks", selector: { boolean: {} } },
          ],
        },
        { name: "smart_devices", selector: { device: { multiple: true, filter: [{ integration: SMART_SNIFFER }] } } },
      ],
      computeLabel: (schema, _data, hass) => {
        const h = hass || (globalThis.document?.querySelector("home-assistant")?.hass);
        return t(h).label[schema.name] || schema.name;
      },
    };
  }

  static getStubConfig(hass) {
    const entry = Object.values(hass?.entities || {}).find((e) => e && e.platform === DOMAIN && e.device_id);
    return { device_id: entry ? entry.device_id : "", show_system: false, show_volumes: true, show_disks: true };
  }

  setConfig(config) {
    if (!config || typeof config !== "object") throw new Error("Invalid configuration");
    this._config = { show_system: false, show_volumes: true, show_disks: true, ...config };
    this._sig = null;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const sig = this._signature();
    if (sig !== this._sig) {
      this._sig = sig;
      this._render();
    }
  }

  get hass() {
    return this._hass;
  }

  getCardSize() {
    const ents = collectEntities(this._hass, this._config?.device_id);
    return 2 + Object.keys(ents.arrays).length + Object.keys(ents.volumes).length + Object.keys(ents.disks).length;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  _signature() {
    const hass = this._hass;
    if (!hass || !this._config) return "";
    const ents = collectEntities(hass, this._config.device_id);
    const ids = [
      ...Object.values(ents.device),
      ...Object.values(ents.arrays).flatMap((o) => Object.values(o)),
      ...Object.values(ents.volumes).flatMap((o) => Object.values(o)),
      ...Object.values(ents.disks).flatMap((o) => Object.values(o)),
    ];
    const parts = ids.map((id) => {
      const st = hass.states[id];
      return st ? `${id}=${st.state}|${st.last_updated}` : id;
    });
    // relative Zeiten ("vor 3 min") auch ohne neue Zustaende minutenweise auffrischen
    parts.push(String(Math.floor(Date.now() / 60000)));
    return parts.join(";");
  }

  _render() {
    if (!this._config || !globalThis.document) return;
    if (!this.shadowRoot) this.attachShadow({ mode: "open" });
    const hass = this._hass;
    const tx = t(hass);
    const cfg = this._config;
    let body;
    if (!cfg.device_id) {
      body = `<div class="empty">${esc(tx.no_device)}</div>`;
    } else if (!hass) {
      body = `<div class="empty">${esc(tx.loading)}</div>`;
    } else {
      body = this._renderBody(hass, tx, cfg);
    }
    this.shadowRoot.innerHTML = `<style>${STYLE}</style><ha-card>${body}</ha-card>`;
  }

  _renderBody(hass, tx, cfg) {
    const ents = collectEntities(hass, cfg.device_id);
    const device = hass.devices?.[cfg.device_id];
    const name = cfg.title || device?.name_by_user || device?.name || "NAS Owl";
    const state = overallState(hass, ents);
    const chipText = { ok: tx.ok, problem: tx.problem, unreachable: tx.unreachable, loading: tx.loading }[state];
    const last = hass.states[ents.device.last_update];
    const sub = last && last.state && last.state !== "unknown" && last.state !== "unavailable"
      ? `${tx.data_age}: ${relTime(last.state, Date.now(), hass)}`
      : "";
    let html = `<div class="head"><div class="icon">🗄️</div><div class="titles"><div class="name">${esc(name)}</div>`
      + `<div class="sub">${esc(sub)}</div></div><span class="chip ${state}">${esc(chipText)}</span></div>`;

    const alarmState = hass.states[ents.device.alarms];
    const alarms = Array.isArray(alarmState?.attributes?.alarms) ? alarmState.attributes.alarms : [];
    if (alarms.length) {
      html += `<div class="section"><h4>${esc(tx.alarms)}</h4>`;
      for (const a of alarms) {
        html += `<div class="alarm ${esc(a.severity)}"><div class="at">${esc(a.title)}</div><div class="am">${esc(a.message)}</div></div>`;
      }
      html += `</div>`;
    }

    const arrays = Object.entries(ents.arrays)
      .map(([nm, ids]) => ({ nm, ids, st: hass.states[ids.status] }))
      .filter((a) => a.st)
      .sort((a, b) => (a.st.attributes.role === "data" ? 0 : 1) - (b.st.attributes.role === "data" ? 0 : 1) || a.nm.localeCompare(b.nm));
    if (arrays.length) {
      html += `<div class="section"><h4>RAID</h4>`;
      for (const a of arrays) {
        const attrs = a.st.attributes || {};
        const status = a.st.state;
        const isData = attrs.role === "data";
        if (!isData && !cfg.show_system && statusClass(status) === "ok") continue;
        const meta = [attrs.level, isData ? (attrs.mount || "").split("/").pop() : tx[attrs.role] || attrs.role].filter(Boolean).join(" · ");
        html += `<div class="array"><div class="row"><span class="grow"><b>${esc(a.nm)}</b> <span class="muted">${esc(meta)}</span></span>`
          + `<span class="st ${statusClass(status)}">${esc(typeof hass.formatEntityState === "function" ? fmtState(hass, a.ids.status) : tx.status[status] || status)}</span></div>`;
        const pills = memberPills(attrs);
        if (pills.length) {
          html += `<div class="pills">${pills.map((p) => `<span class="pill ${esc(p.symbol)}" title="${esc(tx.member[p.symbol] || p.symbol)}">${esc(p.dev)} ${esc(p.symbol === "_" ? tx.missing_disk : tx.member[p.symbol] || p.symbol)}</span>`).join("")}</div>`;
        }
        const progress = num(hass, a.ids.progress);
        if (progress !== null) {
          const finish = hass.states[a.ids.finish];
          const finishTxt = finish && !["unknown", "unavailable"].includes(finish.state)
            ? ` · ${tx.finish} ${fmtTime(hass, finish.state)}`
            : "";
          html += `<div class="bar warn"><div style="width:${Math.min(100, Math.max(0, progress))}%"></div></div>`
            + `<div class="muted">${esc(fmtState(hass, a.ids.progress))}${esc(finishTxt)}</div>`;
        }
        html += `</div>`;
      }
      html += `</div>`;
    }

    if (cfg.show_volumes !== false && Object.keys(ents.volumes).length) {
      html += `<div class="section"><h4>${esc(tx.volumes)}</h4>`;
      for (const [vol, ids] of Object.entries(ents.volumes).sort()) {
        const pct = num(hass, ids.used_pct);
        if (pct === null) continue;
        const cls = pct >= 95 ? "bad" : pct >= 85 ? "warn" : "";
        const free = fmtState(hass, ids.free);
        html += `<div class="row"><span class="grow">${esc(vol)}</span><span class="muted">${esc(fmtState(hass, ids.used_pct))}`
          + `${free ? ` · ${esc(free)} ${esc(tx.free)}` : ""}</span></div>`
          + `<div class="bar ${cls}"><div style="width:${Math.min(100, pct)}%"></div></div>`;
      }
      html += `</div>`;
    }

    if (cfg.show_disks !== false && Object.keys(ents.disks).length) {
      html += `<div class="section"><h4>${esc(tx.disks)}</h4>`;
      const manual = Array.isArray(cfg.smart_devices) ? cfg.smart_devices : [];
      Object.entries(ents.disks).sort().forEach(([disk, ids], idx) => {
        const lastSt = hass.states[ids.last_active];
        const attrs = lastSt?.attributes || {};
        const ssDevice = manual[idx] || attrs.smart_sniffer_device_id || null;
        let temp = null;
        let health = null;
        if (ids.temperature || ids.health) {
          temp = ids.temperature ? fmtState(hass, ids.temperature) : null;
          const h = hass.states[ids.health];
          health = h ? (h.state === "on" ? tx.smart_bad : h.state === "off" ? tx.smart_ok : null) : null;
        } else if (ssDevice) {
          const ss = smartSnifferEntities(hass, ssDevice);
          temp = ss.temperature ? fmtState(hass, ss.temperature) : null;
          const h = hass.states[ss.health];
          health = h ? (h.state === "on" ? tx.smart_bad : h.state === "off" ? tx.smart_ok : null) : null;
        }
        let activity = "";
        if (lastSt && !["unknown", "unavailable"].includes(lastSt.state)) {
          const ageSec = (Date.now() - Date.parse(lastSt.state)) / 1000;
          activity = ageSec < 600 ? tx.active_now : `${tx.idle_since} ${duration(ageSec, hass)}`;
        }
        const right = [temp, health].filter(Boolean).join(" · ");
        const model = diskModel(attrs.model, ssDevice ? hass.devices?.[ssDevice]?.model : null);
        html += `<div class="disk"><div class="row"><span class="dn">${esc(disk)}</span>`
          + `<span class="grow muted ell">${esc(model)}</span><span>${esc(right)}</span></div>`
          + `<div class="muted">${esc(activity)}</div></div>`;
      });
      html += `</div>`;
    }
    if (!arrays.length && !Object.keys(ents.volumes).length) {
      html += `<div class="empty">${esc(state === "unreachable" ? tx.unreachable : tx.loading)}</div>`;
    }
    return html;
  }
}

if (globalThis.customElements && !globalThis.customElements.get("nas-owl-card")) {
  globalThis.customElements.define("nas-owl-card", NasOwlCard);
  globalThis.customCards = globalThis.customCards || [];
  if (!globalThis.customCards.some((c) => c.type === "nas-owl-card")) {
    globalThis.customCards.push({
      type: "nas-owl-card",
      name: "NAS Owl",
      description: "RAID, volumes, disks and alarms of a WD My Cloud (OS 5) - NAS Owl integration",
      preview: true,
      documentationURL: "https://github.com/how-deep-the-rabbit-hole-goes/nas-owl",
    });
  }
  console.info(`%c NAS Owl card %c ${CARD_VERSION} `, "background:#1e3a5f;color:#fff", "background:#e3eef8;color:#1e3a5f");
}

export { NasOwlCard };

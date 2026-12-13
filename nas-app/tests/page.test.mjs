// Tests fuer das Skript der NAS-Seite (nas_owl/web/index.html), ohne Browser: node --test nas-app/tests/page.test.mjs
// SPDX-License-Identifier: MIT
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const html = readFileSync(new URL("../nas_owl/web/index.html", import.meta.url), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const status = JSON.parse(readFileSync(new URL("../../tests/fixtures/md/01-healthy/expected.json", import.meta.url), "utf8"));

const GESPEICHERT = { ok: true, status: 200, json: async () => ({ ok: true }) };
const ABGEWIESEN = { ok: false, status: 403, json: async () => { throw new Error("kein JSON"); } };
const warten = async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setImmediate(r)); };

// Fuehrt das Skript aus, als waere die Seite unter "pfad" geladen. el = angefasste Elemente nach ID.
async function laden(pfad, { antwort = GESPEICHERT, smart = "app" } = {}) {
  const el = {};
  const get = (id) => (el[id] ??= { innerHTML: "", textContent: "", value: "", checked: false, disabled: false });
  const posts = [];
  const timer = [];
  const fetch = async (url, opt) => {
    if (url === "/nas_owl/status.json") return { ok: true, status: 200, json: async () => ({ ...status, smart_source: smart }) };
    posts.push({ url, opt });
    return antwort;
  };
  new Function("document", "location", "fetch", "setTimeout", script)(
    { getElementById: get }, { pathname: pfad, protocol: "http:", host: "nas" }, fetch, (f) => timer.push(f));
  await warten();
  return { get, posts, timer };
}

test("offene Adresse /nas_owl/: Zustand ja, Einstellungen nein", async () => {
  for (const pfad of ["/nas_owl/", "/nas_owl/index.html"]) {
    const s = await laden(pfad);
    assert.match(s.get("nasowl_out").innerHTML, /<table>/);
    assert.equal(s.get("nasowl_einst").innerHTML, "");
  }
});

// Das WD-Dashboard laedt /apps/nas_owl/index.html per Ajax in sein eigenes Dokument: location ist dann das Dashboard.
for (const pfad of ["/", "/web/home.php", "/apps/nas_owl/index.html"]) {
  test(`hinter der Anmeldung (${pfad}): Formular vorbelegt, speichert an die feste Adresse`, async () => {
    const s = await laden(pfad);
    const formular = s.get("nasowl_einst").innerHTML;
    assert.match(formular, /<option value='300' selected>5 min<\/option>/);
    assert.match(formular, /<option value='1800' selected>30 min<\/option>/);
    assert.match(formular, /id='nasowl_md' checked/);
    s.get("nasowl_iv").value = "60";
    s.get("nasowl_sm").value = "600";
    s.get("nasowl_md").checked = false;
    s.get("nasowl_sp").onclick();
    await warten();
    assert.equal(s.posts.length, 1);
    const { url, opt } = s.posts[0];
    assert.equal(url, "/apps/nas_owl/settings.php");
    assert.equal(opt.method, "POST");
    assert.equal(opt.credentials, "same-origin");
    assert.equal(opt.headers["X-NAS-Owl"], "1");
    assert.deepEqual(JSON.parse(opt.body), { interval_s: 60, smart_min_age_s: 600, mdns: 0 });
    assert.equal(s.get("nasowl_msg").textContent, "Gespeichert.");
    assert.equal(s.timer.length, 1, "Seite laedt danach neu");
  });
}

test("Fehler der NAS wird angezeigt, der Knopf bleibt benutzbar", async () => {
  const s = await laden("/", { antwort: ABGEWIESEN });
  s.get("nasowl_sp").onclick();
  await warten();
  assert.equal(s.get("nasowl_msg").textContent, "Nicht gespeichert: HTTP 403");
  assert.equal(s.get("nasowl_sp").disabled, false);
});

test("SMART-Hinweis passt zur Quelle", async () => {
  assert.match((await laden("/")).get("nasowl_einst").innerHTML, /weckt sie nie/);
  assert.match((await laden("/", { smart: "off" })).get("nasowl_einst").innerHTML, /Gerade ohne Wirkung/);
});

test("im Dashboard eingebettet: alle IDs und CSS-Regeln tragen das Praefix nasowl", () => {
  for (const [, id] of html.matchAll(/\bid=["']([a-z]\w*)["']/g)) assert.match(id, /^nasowl/);
  const css = html.split("<style>")[1].split("</style>")[0].replace(/\/\*.*?\*\//gs, "");
  for (const [, regel] of css.matchAll(/([^{}]+)\{[^}]*\}/g)) {
    for (const teil of regel.split(",")) assert.match(teil.trim(), /^#nasowl\b/);
  }
});

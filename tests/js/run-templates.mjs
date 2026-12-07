// Generates the dashboard in every language, with and without the optional features, and compiles
// and runs every button-card template ([[[ … ]]]) in it against made-up states. A template that
// throws renders nothing, and no Python test can see that. Run: node tests/js/run-templates.mjs
const file = new URL("../../custom_components/cozify_han/frontend/cozify-han-strategy.js", import.meta.url);
const registry = new Map();
globalThis.HTMLElement = class {};
globalThis.window = globalThis;
globalThis.location = { pathname: "/cozify-han/overview" };
globalThis.document = { createElement: () => ({}), querySelector: () => null };
globalThis.customElements = {
  define: (tag, cls) => registry.set(tag, cls),
  get: (tag) => (registry.has(tag) || !tag.includes("cozify") ? (registry.get(tag) ?? true) : undefined),
  whenDefined: async () => true,
};
await import(file);
const strategy = [...registry.entries()].find(([tag]) => tag.startsWith("ll-strategy-dashboard-"))[1];

// every entity key the views read (e.foo, e["foo"], E.foo), enumerable, as dashboard.meters() sends
// them; keys built at run time (cost_${…}) still resolve through the proxy
const source = (await import("node:fs")).readFileSync(file, "utf8");
const keys = [...new Set([...source.matchAll(/\b[eE]\.([a-z][a-z0-9_]*)\b/g), ...source.matchAll(/\be\["([a-z][a-z0-9_]*)"\]/g)]
  .map((m) => m[1]))];
const entities = new Proxy(Object.fromEntries(keys.map((k) => [k, `sensor.han_${k}`])),
  { get: (t, key) => (typeof key === "string" ? (t[key] ?? `sensor.han_${key}`) : undefined) });
const state = (id) => ({ entity_id: id, state: "1", attributes: { unit_of_measurement: "W", friendly_name: id } });
const states = new Proxy({}, { get: (_, id) => (typeof id === "string" ? state(id) : undefined), has: () => true });

let templates = 0;
const failures = [];
function walk(value, where) {
  if (typeof value === "string") {
    const m = value.match(/^\s*\[\[\[([\s\S]*)\]\]\]\s*$/);
    if (m) {
      templates += 1;
      try { new Function("states", "entity", "user", "hass", "variables", "html", m[1])(states, state("sensor.han_x"), { name: "u" }, { states }, {}, String); }
      catch (err) { failures.push(`${where}: ${err.message}`); }
    }
  } else if (Array.isArray(value)) value.forEach((v, i) => walk(v, `${where}[${i}]`));
  else if (value && typeof value === "object") for (const [k, v] of Object.entries(value)) walk(v, `${where}.${k}`);
}

if (keys.length < 30) failures.push(`only ${keys.length} entity keys found in the strategy`);
for (const language of ["en", "fi", "sv"]) {
  for (const on of [true, false]) {
    // the shape of dashboard.meters()
    const meter = { entry_id: "e1", title: "Koti", host: "10.0.0.2", loaded: true, learning: on, learning_elsewhere: false, test: false, report: on,
      setup: on, sse: on, pricing: { configured: on, tariffs: on, low: 10, high: 20, cheap_hours: 3 },
      entities, appliances: on ? ["sensor.han_fridge"] : [], seed_names: on ? [{ sv: "Kylskåp", fi: "Jääkaappi", en: "Fridge" }] : [] };
    const hass = { language, locale: { language }, states, user: { is_admin: true },
      callWS: async () => ({ meters: [meter] }) };
    const out = await strategy.generate({ advanced: true, language }, hass);
    // overview, cost, appliances, technology, diagnostics: every view is generated and checked
    if (out.views.length !== 5) failures.push(`${language}: ${out.views.length} views, expected 5`);
    walk(out, `${language}/${on ? "all" : "minimal"}`);
  }
}
// Several houses: every navigate action must open a view that exists (the paths carry a per-house prefix).
{
  const house = (entry_id, title) => ({ entry_id, title, host: "10.0.0.2", loaded: true, learning: false, learning_elsewhere: false,
    test: false, report: false, setup: true, sse: true, pricing: { configured: true, tariffs: false, low: 10, high: 20, cheap_hours: 3 },
    entities, appliances: [], seed_names: [] });
  const hass = { language: "en", locale: { language: "en" }, states, user: { is_admin: true },
    callWS: async () => ({ meters: [house("e1", "Home"), house("e2", "Cottage")] }) };
  const out = await strategy.generate({ advanced: true, language: "en" }, hass);
  const paths = new Set(out.views.map((v) => v.path));
  let checked = 0;
  const visit = (value) => {
    if (Array.isArray(value)) return value.forEach(visit);
    if (!value || typeof value !== "object") return;
    if (value.action === "navigate" && typeof value.navigation_path === "string") {
      let to = value.navigation_path;
      const m = to.match(/^\s*\[\[\[([\s\S]*)\]\]\]\s*$/);
      if (m) to = new Function(m[1])();
      const [, dash, view] = to.split("/");
      if (dash === window.location.pathname.split("/")[1]) {
        checked += 1;
        if (!paths.has(view)) failures.push(`two houses: ${to} opens no view (views: ${[...paths].join(", ")})`);
      }
    }
    Object.values(value).forEach(visit);
  };
  visit(out);
  if (!checked) failures.push("two houses: no navigate action inside the dashboard found");
  if (![...paths].some((p) => p.endsWith("-diagnostics"))) failures.push("two houses: no per-house diagnostics view");
}
if (failures.length) {
  console.error(`${failures.length} of ${templates} templates throw:\n` + [...new Set(failures)].join("\n"));
  process.exit(1);
}
console.log(`${templates} templates run`);

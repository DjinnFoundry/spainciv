// The projected climate of a month on the map, from clima_futuro.json and its clima_futuro_<ssp>_<period>.json files
// (docs/DATA_CONTRACTS.md): each hex's change against 1971-2000 for a variable, a month, a scenario and a horizon, what
// the tooltip says of it, Spain's bars and a province's table. No DOM, so tests/test_clima_futuro_js.py runs it in node.
//
// Values come as integers (× the variable's scale; the rain change in whole %) and the agreement hatch as base64
// bitsets in the order of the land hexes (hex.js landCells, DECISIONS A467); both are decoded here, once per
// scenario-horizon file.

// AdapteCCa's periods and their years (clima_futuro.json `horizons` says the same; tests/test_clima_futuro_js.py
// checks it), so the horizon row has its labels before the file loads.
export const HORIZON_YEARS = { near_future: "2011-2040", medium_future: "2041-2070", far_future: "2071-2100" };
export const HORIZONS = Object.keys(HORIZON_YEARS);
export const SCENARIOS = ["ssp126", "ssp245", "ssp370", "ssp585"];
export const DEFAULT_SCENARIO = "ssp245"; // a convention for the first pick, not a likelihood
export const PROJECTED = ["temp", "prec", "frost", "tropical"]; // AdapteCCa has no sunshine projection
const YEAR = 12; // index of the annual value
// Days of each month, to give the models' rain (mm a day) as the month's total in mm, the unit of the observed grid.
// February's 28.25 is a convention (one leap year in four).
export const MONTH_DAYS = [31, 28.25, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
// The lens of a projected variable in future mode shows the change with these decimals.
export const DECIMALS = { temp: 1, prec: 0, frost: 1, tropical: 1 };
// Colour ramps of the change: temperature yellow to dark red (AdapteCCa's anomYlRd), rain brown to green around 0,
// frost from its largest fall up to 0, tropical nights from 0.
export const RAMPS = {
  temp: ["#fff7bc", "#fee391", "#fdb663", "#f4813c", "#df4f26", "#b52317", "#7a0a12"],
  prec: ["#6b3d10", "#a8702a", "#d9b46a", "#f2ecd8", "#8fc79a", "#3f9a5c", "#14592f"],
  frost: ["#0b2a5e", "#2a5ea0", "#5d93c7", "#9cc3df", "#d3e6f1", "#f4f2ea"],
  tropical: ["#f6f0e4", "#f3cf9c", "#ec9f5f", "#d76a3b", "#a83a2a", "#6a1424"],
};

/** "2041-2070" (the URL's form) → "medium_future", or null. */
export const parseHorizon = (v) => HORIZONS.find((p) => HORIZON_YEARS[p] === String(v)) ?? null;
/** "ssp245" → "ssp245" when it is one of the four, else null. */
export const parseScenario = (v) => (SCENARIOS.includes(String(v)) ? String(v) : null);
export const comboKey = (scenario, period) => `${scenario}_${period}`;
/** "ssp245" → "SSP2-4.5". */
export const scenarioName = (s) => `SSP${s[3]}-${s[4]}.${s[5]}`;

/** The URL hash key of each part of a pick. */
export const HASH_KEYS = { horizon: "clima_horizonte", scenario: "escenario" };
/** Links made before DECISIONS A475 carry the horizon under "horizonte", which proyecciones/ also wrote: a range of
 *  years there is ours, a single year is a population projection's. */
export const LEGACY_HORIZON = { key: "horizonte", accepts: (v) => /^\d{4}-\d{4}$/.test(v) };

/** The URL values of a pick, {horizon, scenario} (HASH_KEYS names their keys), or nulls in observed mode. A variable
 *  without a projection (sunshine) has no horizon. */
export function hashKeys(pick, variable) {
  if (!pick || !PROJECTED.includes(variable)) return { horizon: null, scenario: null };
  return { horizon: HORIZON_YEARS[pick.period], scenario: pick.scenario };
}

/** A pick from the URL's values: {period, scenario} or null (observed mode, or a variable with no projection). */
export function pickFromHash({ horizon, scenario }, variable) {
  const period = parseHorizon(horizon);
  if (!period || !PROJECTED.includes(variable)) return null;
  return { period, scenario: parseScenario(scenario) ?? DEFAULT_SCENARIO };
}

function bits(text, n) {
  const raw = typeof atob === "function" ? Uint8Array.from(atob(text), (c) => c.charCodeAt(0)) : Buffer.from(text, "base64");
  const out = new Uint8Array(n);
  for (let k = 0; k < n; k++) out[k] = (raw[k >> 3] >> (k & 7)) & 1;
  return out;
}

const changeScale = (doc, v) => (doc.vars[v].change === "rel" ? 1 : doc.vars[v].scale);
const div = (row, s) => row.map((x) => (x == null ? null : x / s));

/** clima_futuro.json on a map: ctx = {n: hexes, cells: the land hexes, landCells(owner), the file's rows}. Its
 *  scenario-horizon files join with addCombo. */
export function futureModel(doc, ctx) {
  const index = new Int32Array(ctx.n).fill(-1);
  ctx.cells.forEach((c, k) => (index[c] = k));
  const ref = Object.fromEntries(Object.keys(doc.vars).map((v) => [v, doc.ref[v].map((row) => div(row, doc.vars[v].scale))]));
  return { doc, ctx, index, ref, combos: new Map() };
}

/** Decodes a clima_futuro_<ssp>_<period>.json into the model (once). */
export function addCombo(model, file) {
  const key = comboKey(file.scenario, file.period);
  if (model.combos.has(key)) return model.combos.get(key);
  const { doc } = model, n = model.ctx.cells.length;
  const combo = {
    change: Object.fromEntries(Object.entries(file.change).map(([v, rows]) => [v, rows.map((r) => div(r, changeScale(doc, v)))])),
    range: Object.fromEntries(Object.entries(file.range).map(([v, r]) => [v, { min: div(r.min, changeScale(doc, v)), max: div(r.max, changeScale(doc, v)) }])),
    hatch: Object.fromEntries(Object.entries(file.hatch).map(([v, rows]) => [v, rows.map((b) => bits(b, n))])),
  };
  model.combos.set(key, combo);
  return combo;
}

/**
 * One month (1–12) of a projected variable for a pick {scenario, period}: values[i] (the change, null off the model
 * grid), domain (one for every month and combination), hatched(i) and facts(i) for the tooltip:
 *   {change, ref, fut: the models' 1971-2000 and future values (rain as the month's total in mm), tmax: the change
 *    of the mean daily maximum (temperature only), min, max: the 11 models' annual change, hatched}
 */
export function futureLayer(model, variable, month, pick) {
  if (!PROJECTED.includes(variable)) throw new Error(`clima: no projection of ${variable}`);
  const combo = model.combos.get(comboKey(pick.scenario, pick.period));
  if (!combo) throw new Error(`clima: ${comboKey(pick.scenario, pick.period)} not loaded`);
  const { doc, ctx, index, ref } = model, m = month - 1;
  const row = combo.change[variable][m], flags = combo.hatch[variable][m];
  const values = new Array(ctx.n).fill(null);
  for (let i = 0; i < ctx.n; i++) if (index[i] >= 0) values[i] = row[index[i]];
  const hatched = (i) => index[i] >= 0 && row[index[i]] != null && flags[index[i]] === 1; // no value, no hatch
  function facts(i) {
    const k = index[i];
    if (k < 0 || row[k] == null) return null;
    const rel = doc.vars[variable].change === "rel";
    const raw = ref[variable][m][k], c = row[k];
    const r = raw == null ? null : raw * (rel ? MONTH_DAYS[m] : 1);
    const fut = r == null ? null : rel ? r * (1 + c / 100) : r + c;
    return {
      change: c, ref: r, fut, tmax: variable === "temp" ? combo.change.tmax[m][k] : null,
      min: combo.range[variable].min[k], max: combo.range[variable].max[k], hatched: flags[k] === 1,
    };
  }
  return { values, domain: doc.domains[variable], hatched, facts };
}

/**
 * The tooltip's lines under the change (facts from futureLayer). say(key, params) is i18n's t; fmt = {change(v): a
 * change in the lens's signed form, model(v): a model value in the observed lens's unit, tmax(v): a signed change of
 * the mean daily maximum};
 * observed: the hex's ROCIO 1991-2020 value, formatted, or null; models: how many.
 */
export function futureTipLines(f, { say, fmt, observed = null, models = 11, variable }) {
  if (!f) return [];
  const lines = [say("clima.futuro.tip.against", { n: models })];
  if (f.ref != null && f.fut != null) lines.push(say("clima.futuro.tip.models", { ref: fmt.model(f.ref), fut: fmt.model(f.fut) }));
  if (f.tmax != null) lines.push(say("clima.futuro.tip.tmax", { value: fmt.tmax(f.tmax) }));
  if (f.min != null && f.max != null) {
    lines.push(say("clima.futuro.tip.range", { n: models, min: fmt.change(f.min), max: fmt.change(f.max) }));
  }
  if (observed != null) lines.push(say(`clima.futuro.tip.observed${variable === "frost" ? ".frost" : ""}`, { value: observed }));
  if (f.hatched) lines.push(say("clima.futuro.tip.hatched"));
  return lines;
}

/** Spain's change by month for a pick (the mean of every land hex, the islands included), and the 11 models' annual
 *  range: {months, min, max}. */
export function spainChange(model, pick, variable) {
  const s = model.doc.spain[comboKey(pick.scenario, pick.period)][variable];
  return { months: s.change.slice(0, YEAR), year: s.change[YEAR], min: s.min, max: s.max };
}

/** The month strip's bars: each month's |change| for Spain as 0..1 of the largest (from 0, so a bar's length is the
 *  size of the change; the strip colours a fall apart). */
export function spainBars(model, pick, variable) {
  const { months } = spainChange(model, pick, variable);
  const top = Math.max(...months.map((v) => Math.abs(v ?? 0)));
  return months.map((v) => (top > 0 && v != null ? Math.abs(v) / top : 0));
}

/** A province's annual change: rows = horizons, columns = scenarios, each {change, min, max} or null. */
export function provinceTable(model, code, variable) {
  const p = model.doc.provinces[code];
  if (!p) return null;
  return HORIZONS.map((period) => ({
    period, years: HORIZON_YEARS[period],
    cells: SCENARIOS.map((scenario) => ({ scenario, ...(p[comboKey(scenario, period)]?.[variable] ?? { change: null }) })),
  }));
}

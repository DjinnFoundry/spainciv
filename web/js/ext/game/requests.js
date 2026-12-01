// "Encargos de los consejeros" / "Advisors' requests", without the DOM: a daily variant of the game in which an
// advisor asks for a hex that meets two or three conditions ("más de 1.000 m de altitud media y renta por persona por
// encima de la de España"). requestsPanel.js draws it; tests/test_game_requests_js.py runs it in node on Spain's data.
//
// Every condition is a threshold on one measure of the hex: a lens value as the map shows it (the population-weighted
// mean of its municipalities, or the hex's own measure), the hex's mean elevation (world.json), or a climate normal
// of AEMET's ROCIO grid (clima.json, never its province fallback). The thresholds are conventions of the game; the
// values come from the sources. The pool of requests is built here from the data, so everyone with the same data gets
// the same request on the same day (the hex game's day number, puzzle.js).
import { t } from "../../i18n.js";
import { dollars, fixed, int, pct } from "../../format.js";
import { exactLensValue } from "../../ui/lenses.js";
import { dailyCell, shuffled } from "./puzzle.js";

export { recordResult, currentStreak, NO_STATS } from "./puzzle.js";

export const MAX_TRIES = 5;
export const MIN_ANSWERS = 25; // a request fits at least this many land hexes…
export const MIN_PROVINCES = 3; // …in at least this many provinces…
export const MAX_SHARE = 0.1; // …and at most this share of Spain's land hexes
export const REDUNDANT = 0.1; // leaving any one condition out must add more than this share to the answers
export const REQUEST_SEED = 1209;

// The climate normals read from clima.json's grid: the annual figure is the sum of the twelve monthly normals, or one
// month's value when `month` is given.
const CLIMA_STEP = { prec: 1, frost: 0.1, tropical: 0.1, tmax: 0.1 };

/**
 * The catalogue, in the order that names the asking advisor (the advisor of a request's first condition).
 * measure: {lens} (a lens of lenses.json), "elev" (world.json, ETOPO) or {clima, month?} (clima.json grid).
 * op: ">", ">=" or "<"; threshold: a number in the measure's unit, or "national" (the lens's figure for Spain).
 * A request never has two conditions on the same measure (family). Elevation and climate name their source here;
 * a lens names its own.
 */
export const CONDITIONS = [
  { id: "alto", advisor: "explorer", measure: "elev", op: ">", threshold: 1000, source: "etopo_es" },
  { id: "bajo", advisor: "explorer", measure: "elev", op: "<", threshold: 200, source: "etopo_es" },
  { id: "lluvioso", advisor: "land", measure: { clima: "prec" }, op: ">", threshold: 1000, source: "aemet_rocio" },
  { id: "seco", advisor: "land", measure: { clima: "prec" }, op: "<", threshold: 350, source: "aemet_rocio" },
  { id: "heladas", advisor: "land", measure: { clima: "frost" }, op: ">=", threshold: 60, source: "aemet_rocio" },
  { id: "sin_heladas", advisor: "land", measure: { clima: "frost" }, op: "<", threshold: 1, source: "aemet_rocio" },
  { id: "noches", advisor: "land", measure: { clima: "tropical" }, op: ">=", threshold: 30, source: "aemet_rocio" },
  { id: "julio", advisor: "land", measure: { clima: "tmax", month: 7 }, op: ">", threshold: 33, source: "aemet_rocio" },
  { id: "bosque", advisor: "land", measure: { lens: "forest" }, op: ">", threshold: 0.5 },
  { id: "lobo", advisor: "land", measure: { lens: "wolf" }, op: ">", threshold: 0.5 },
  { id: "renta", advisor: "prosperity", measure: { lens: "income" }, op: ">", threshold: "national" },
  { id: "hospital15", advisor: "prosperity", measure: { lens: "hospital" }, op: "<", threshold: 15 },
  { id: "hospital30", advisor: "prosperity", measure: { lens: "hospital" }, op: "<", threshold: 30 },
  { id: "fibra", advisor: "knowledge", measure: { lens: "broadband" }, op: ">", threshold: 0.95 },
  { id: "museo", advisor: "knowledge", measure: { lens: "museums" }, op: ">=", threshold: 1 },
  { id: "sol", advisor: "energy", measure: { lens: "solar_ghi" }, op: ">", threshold: 1800 },
  { id: "viento", advisor: "energy", measure: { lens: "wind_speed" }, op: ">", threshold: 7 },
  { id: "castillo", advisor: "military", measure: { lens: "castles" }, op: ">=", threshold: 1 },
  { id: "fiesta", advisor: "culture", measure: { lens: "fiestas" }, op: ">=", threshold: 1 },
  { id: "bic3", advisor: "culture", measure: { lens: "heritage" }, op: ">=", threshold: 3 },
  { id: "playa", advisor: "culture", measure: { lens: "beaches" }, op: ">=", threshold: 1 },
  { id: "denso", advisor: "people", measure: { lens: "density" }, op: ">", threshold: 1000 },
  { id: "bares", advisor: "commerce", measure: { lens: "bars" }, op: ">", threshold: 2 },
];

/** The measure a condition reads: the lens id, the clima variable (with its month) or "elev". */
export const family = (c) => c.measure.lens || (c.measure.clima ? c.measure.clima + (c.measure.month || "") : c.measure);

// The precision a lens value is written with in a try, and so compared with: what the player reads is what counts
// ("50 %" never passes "más del 50 %"). A share to 0.1 %, a float to its decimals (0.1 without), anything else whole.
function lensStep(lens) {
  if (lens.format === "pct") return 0.001;
  if (lens.format === "float") return 10 ** -(lens.decimals ?? 1);
  return 1;
}
const decimalsOf = (step) => Math.max(0, -Math.floor(Math.log10(step) + 1e-9));

/**
 * Everything the requests read, worked out once: {conds, land, pool, answers(req), provinces(req), check(req, cell)}.
 * ctx: {w (world.js prepareWorld), lenses: Map<id, lens>, clima (clima.json) or null}. A condition whose measure is
 * missing (no such lens, no clima) is left out; the pool is every valid request of 2 or 3 conditions, in catalogue
 * order (see `valid`).
 */
export function requestData({ w, lenses, clima = null }) {
  const { raw, grid } = w;
  const land = [];
  for (let i = 0; i < grid.size; i++) if (raw.owner[i] >= 0 && raw.county[i] >= 0) land.push(i);
  const at = new Int32Array(grid.size).fill(-1);
  land.forEach((c, k) => (at[c] = k));
  const climaAt = new Int32Array(grid.size).fill(-1);
  (clima?.cells || []).forEach((c, k) => (climaAt[c] = k));

  const words = Math.ceil(land.length / 32);

  // Each condition with its measure: value(cell) → the value at the precision it is written with, or null.
  const conds = [];
  for (const c of CONDITIONS) {
    let lens = null, step, read;
    if (c.measure === "elev") {
      if (!raw.elev) continue;
      step = 1;
      read = (cell) => raw.elev[cell];
    } else if (c.measure.clima) {
      const months = clima?.grid?.[c.measure.clima];
      if (!months || months.length !== 12) continue;
      step = CLIMA_STEP[c.measure.clima];
      const m = c.measure.month;
      read = (cell) => {
        const k = climaAt[cell];
        if (k < 0) return null;
        return m ? months[m - 1][k] : months.reduce((s, x) => (s == null || x[k] == null ? null : s + x[k]), 0);
      };
    } else {
      lens = lenses.get(c.measure.lens);
      if (!lens?.values || lens.format === "category") continue;
      if (c.threshold === "national" && lens.national == null) continue;
      step = lensStep(lens);
      read = (cell) => lens.values[cell];
    }
    const threshold = c.threshold === "national" ? lens.national : c.threshold;
    const units = Math.round(threshold / step);
    const value = (cell) => {
      const v = read(cell);
      return v == null || !Number.isFinite(v) ? null : Math.round(v / step);
    };
    const passes = (u) => u != null && (c.op === ">" ? u > units : c.op === ">=" ? u >= units : u < units);
    const bits = new Uint32Array(words); // bit k: land[k] passes
    land.forEach((cell, k) => passes(value(cell)) && (bits[k >>> 5] |= 1 << (k & 31)));
    conds.push({ ...c, family: family(c), lens, source: c.source || lens?.source, threshold, national: c.threshold === "national", step, bits,
      value: (cell) => { const u = value(cell); return u == null ? null : +(u * step).toFixed(decimalsOf(step)); },
      passes: (cell) => passes(value(cell)) });
  }
  const byId = new Map(conds.map((c) => [c.id, c]));

  // The land hexes that meet every condition of a list, as bits (some 23 × 1,800 lists are tried: bits keep it quick).
  const both = (list) => {
    const out = new Uint32Array(list[0].bits);
    for (let j = 1; j < list.length; j++) for (let k = 0; k < words; k++) out[k] &= list[j].bits[k];
    return out;
  };
  const ones = (x) => {
    x -= (x >>> 1) & 0x55555555;
    x = (x & 0x33333333) + ((x >>> 2) & 0x33333333);
    return Math.imul((x + (x >>> 4)) & 0x0f0f0f0f, 0x01010101) >>> 24;
  };
  const count = (list) => {
    const b = both(list);
    let n = 0;
    for (let k = 0; k < words; k++) n += ones(b[k]);
    return n;
  };
  const answersOf = (list) => {
    const b = both(list), out = [];
    for (let k = 0; k < words; k++) for (let x = b[k]; x; x &= x - 1) out.push(land[32 * k + 31 - Math.clz32(x & -x)]);
    return out;
  };
  const provincesOf = (cells) => new Set(cells.map((c) => raw.owner[c])).size;
  const maxAnswers = Math.floor(MAX_SHARE * land.length);

  // A request is valid with MIN_ANSWERS to MAX_SHARE of the land, in MIN_PROVINCES or more, and no condition that
  // leaving out would add REDUNDANT or less to the answers.
  const valid = (list) => {
    const n = count(list);
    if (n < MIN_ANSWERS || n > maxAnswers) return null;
    if (list.some((_, k) => count(list.filter((__, j) => j !== k)) <= (1 + REDUNDANT) * n)) return null;
    if (provincesOf(answersOf(list)) < MIN_PROVINCES) return null;
    return n;
  };
  const pool = [];
  const add = (list) => {
    if (new Set(list.map((c) => c.family)).size !== list.length) return;
    const n = valid(list);
    if (n != null) pool.push({ id: list.map((c) => c.id).join("+"), conds: list.map((c) => c.id), n });
  };
  for (let a = 0; a < conds.length; a++) {
    for (let b = a + 1; b < conds.length; b++) {
      add([conds[a], conds[b]]);
      for (let c = b + 1; c < conds.length; c++) add([conds[a], conds[b], conds[c]]);
    }
  }

  const list = (req) => req.conds.map((id) => byId.get(id));
  return {
    conds, byId, land, pool,
    /** The land hexes that meet every condition of the request, in cell order. */
    answers: (req) => answersOf(list(req)),
    /** How many provinces those hexes are in. */
    provinces: (req) => provincesOf(answersOf(list(req))),
    /** What a try at `cell` gets: [{cond, value (as written, or null), pass}], in the request's order. */
    check: (req, cell) => list(req).map((cond) => ({ cond, value: cond.value(cell), pass: cond.passes(cell) })),
  };
}

/** The request of day `day`: the pool shuffled once with REQUEST_SEED, day n takes the n-th (as the hex game). */
export const dailyRequest = (pool, day, order = shuffled(pool, REQUEST_SEED)) => (pool.length ? dailyCell(pool, day, order) : null);

export const requestId = (req) => req.id;

/** Today's saved request, if it is today's and the same one (a rebuild can change the pool): else null. */
export const savedRequest = (saved, day, id) => (saved?.request?.day === day && saved.request.id === id ? saved.request : null);

/** Where a request stands after its tries: {won, over, marks: [[pass per condition] per try]}. */
export function standing({ req, tries, check }) {
  const marks = tries.map((cell) => check(req, cell).map((x) => x.pass));
  const won = marks.some((m) => m.every(Boolean));
  return { won, over: won || tries.length >= MAX_TRIES, marks };
}

/** The share text: the request's number, tries, a square per condition per try, the link; no place. */
export function shareText({ day, marks, won, url }) {
  return [
    t("game.req.share.head", { n: day, tries: won ? marks.length : "X", max: MAX_TRIES }),
    marks.map((m) => m.map((p) => (p ? "🟩" : "🟥")).join("")).join(" "),
    url,
  ].join("\n");
}

// --- words ----------------------------------------------------------------------------------------------------------

const clima = (c) => c.measure.clima;

/** The threshold as the request sentence writes it: "1000", "50 %", "15.954 €". */
export function thresholdText(c) {
  if (c.lens?.format === "pct") return pct(c.threshold, 0);
  if (c.lens?.format === "eur") return dollars(c.threshold);
  return Number.isInteger(c.threshold) ? int(c.threshold) : fixed(c.threshold, decimalsOf(c.step));
}

/** A hex's value for a condition as a try writes it: a lens's as its tooltip does, under its name (a count under its
 *  unit, "Castillos: 2", as the hex game's clue 3), to the precision it is compared at; elevation and climate with
 *  their unit. */
export function valueText(c, v) {
  const lens = c.lens;
  if (!lens) return v == null ? t("core.lens.noData") : t(`game.req.v.${family(c)}`, { value: c.step < 1 ? fixed(v, decimalsOf(c.step)) : int(v) });
  if (lens.format === "int" && lens.unit && !lens.unit.includes("/")) return `${lens.unit[0].toUpperCase()}${lens.unit.slice(1)}: ${v == null ? t("core.lens.noData") : int(v)}`;
  let shown = lens;
  if (lens.format === "pct") shown = { ...lens, decimals: decimalsOf(c.step * 100) };
  else if (lens.format === "int" && v != null && Math.abs(v) >= 1000) shown = { ...lens, format: "float", decimals: 0 };
  return `${lens.heading || lens.name}: ${exactLensValue(shown, v)}`;
}

/** The condition as a noun phrase of the request ("más de 1000 m de altitud media"). */
export const conditionText = (c) => t(`game.req.c.${c.id}`, { value: thresholdText(c) });

/** The request in one sentence, from its first condition's advisor. */
export function requestText(g, req) {
  const conds = req.conds.map((id) => g.byId.get(id));
  const adv = conds[0].advisor;
  const parts = conds.map(conditionText);
  const list = parts.length > 1 ? t("game.req.and", { a: parts.slice(0, -1).join(", "), b: parts.at(-1) }) : parts[0];
  return t("game.req.asks", { role: t(`adv.${adv}.role`), area: t(`adv.${adv}.name`), conds: list });
}

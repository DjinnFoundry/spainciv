// "Encargos de los consejeros" / "Advisors' requests", without the DOM: a daily variant of the game in which an
// advisor asks for a hex that meets two or three conditions, in a sentence without figures in the advisor's voice
// («Busca un hexágono en alto y con renta por encima de la media»), with each condition's exact threshold in a compact
// line below it («Altitud media: más de 1000 m», DECISIONS E371). requestsPanel.js draws it;
// tests/test_game_requests_js.py runs it in node on Spain's data.
//
// Every condition is a threshold on one measure of the hex: a lens value as the map shows it (the population-weighted
// mean of its municipalities, or the hex's own measure), the hex's mean elevation (world.json), or a climate normal
// of AEMET's ROCIO grid (clima.json, never its province fallback). The thresholds are conventions of the game; the
// values come from the sources. The pool of requests is built here from the data, so everyone with the same data gets
// the same request on the same day (the hex game's day number, puzzle.js).
import { lang, t } from "../../i18n.js";
import { dollars, fixed, int, pct } from "../../format.js";
import { exactLensValue, formatLensValue } from "../../ui/lenses.js";
import { basisKey } from "../compare/model.js";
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
 * The catalogue. A request lists its conditions in this order; the advisor who asks is drawn from them (`asker`).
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

/** The advisors who ask for requests: those with a condition in the catalogue, in its order (E401). */
export const ADVISORS = [...new Set(CONDITIONS.map((c) => c.advisor))];
/** The lenses the conditions read: their values load before the requests are drawn (requestsPanel.js loadRequests). */
export const LENS_IDS = Object.freeze([...new Set(CONDITIONS.flatMap((c) => (c.measure.lens ? [c.measure.lens] : [])))]);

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
    /** Each hex's province (world.json `owner`), the index of its entry in states.json. */
    owner: raw.owner,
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

/** Today's saved request, if it is today's and the same one (a rebuild can change the pool): else null. */
export const savedRequest = (saved, day, id) => (saved?.request?.day === day && saved.request.id === id ? saved.request : null);

/** Where a request stands after its tries: {won, over, marks: [[pass per condition] per try]}. */
export function standing({ req, tries, check }) {
  const marks = tries.map((cell) => check(req, cell).map((x) => x.pass));
  const won = marks.some((m) => m.every(Boolean));
  return { won, over: won || tries.length >= MAX_TRIES, marks };
}

/** The share text: the request's number, tries (and a mark when the advisor gave a hint, E402), a square per condition
 *  per try, the link; no place. */
/** The share text's first line, «Encargo 8 · 2/5»; also the request's line in «Copiar mi día» (dailies.js). */
export const shareHead = ({ day, tries, won }) => t("game.req.share.head", { n: day, tries: won ? tries : "X", max: MAX_TRIES });

export function shareText({ day, marks, won, url, hint = false }) {
  const head = shareHead({ day, tries: marks.length, won });
  return [
    hint ? t("game.req.share.hint", { head }) : head,
    marks.map((m) => m.map((p) => (p ? "🟩" : "🟥")).join("")).join(" "),
    url,
  ].join("\n");
}

// --- words ----------------------------------------------------------------------------------------------------------

/** Spain's figure when it is a condition's threshold, as a lens writes it, and the words that say how it was arrived
 *  at (the compare legend's, from `national_basis`: income's is the mean per resident of the municipalities with a
 *  figure, E204), or null when it is the source's own. */
const nationalText = (c) => exactLensValue(c.lens, c.threshold);
const nationalBasis = (c) => (basisKey(c.lens) ? t(basisKey(c.lens)) : null);

/** The threshold as the condition's line writes it: "1000", "50 %", "15.954 €, media por habitante…". */
export function thresholdText(c) {
  if (c.national) return [nationalText(c), nationalBasis(c)].filter(Boolean).join(", ");
  if (c.lens?.format === "pct") return pct(c.threshold, 0);
  if (c.lens?.format === "eur") return dollars(c.threshold);
  return Number.isInteger(c.threshold) ? int(c.threshold) : fixed(c.threshold, decimalsOf(c.step));
}

// A lens count with a plain unit ("castillos") is written under its unit, "Castillos: 2", as the hex game's clue 3.
const isCount = (lens) => lens.format === "int" && lens.unit && !lens.unit.includes("/");

// The lens as a try writes it: a share to the 0.1 point it is compared at, a large count in full ("1234", not "1,2 mil").
function shownLens(c, v) {
  const lens = c.lens;
  if (lens.format === "pct") return { ...lens, decimals: decimalsOf(c.step * 100) };
  if (lens.format === "int" && v != null && Math.abs(v) >= 1000) return { ...lens, format: "float", decimals: 0 };
  return lens;
}

/** A hex's value for a condition as a try writes it: a lens's as its tooltip does, under its name (a count under its
 *  unit), to the precision it is compared at; elevation and climate with their unit. */
export function valueText(c, v) {
  const lens = c.lens;
  if (!lens) return v == null ? t("core.lens.noData") : t(`game.req.v.${family(c)}`, { value: c.step < 1 ? fixed(v, decimalsOf(c.step)) : int(v) });
  if (isCount(lens)) return `${lens.unit[0].toUpperCase()}${lens.unit.slice(1)}: ${v == null ? t("core.lens.noData") : int(v)}`;
  return `${lens.heading || lens.name}: ${exactLensValue(shownLens(c, v), v)}`;
}

/**
 * What the map's tooltip adds at `cell` while the request is on, so that every condition can be checked before a try:
 * the climate figures, which no lens shows (the climate lenses show one month), and the lens on the map when its
 * tooltip rounds coarser than the try ("1,8 mil kWh/m²" against "1795 kWh/m²"). Elevation is already in the tooltip
 * ("· 1234 m"), at the same precision; the other lenses are one click away ("Ver la lente"). Values only, no ✓ or ✗.
 */
export function tipValues(g, req, cell, lens = null) {
  return g.check(req, cell).flatMap(({ cond: c, value }) => {
    if (c.measure === "elev") return [];
    if (!c.lens) return [valueText(c, value)];
    if (c.lens !== lens || isCount(c.lens)) return [];
    const raw = c.lens.values[cell];
    return formatLensValue(c.lens, raw, cell) === exactLensValue(shownLens(c, value), value) ? [] : [valueText(c, value)];
  });
}

/** The condition's compact line, with its exact threshold ("Altitud media: más de 1000 m"); Spain's figure, when it is
 *  the threshold, is said here and nowhere else in the tab. */
export const conditionText = (c) => t(`game.req.c.${c.id}`, { value: thresholdText(c) });

/** The condition as the advisor asks for it, without a figure ("en alto", "con buena fibra"). */
export const askText = (c) => t(`game.req.s.${c.id}`);

/** A string's FNV-1a hash: the seed that draws a request's advisor (and, in caracter.js, breaks a tie between its
 *  characters). */
export const hash = (s) => [...s].reduce((h, ch) => Math.imul(h ^ ch.charCodeAt(0), 16777619) >>> 0, 2166136261);

/** The condition a request's advisor is drawn for: one of its conditions, drawn with its id as the seed, so the same
 *  every time the request comes up. */
export const askedCondition = (g, req) => g.byId.get(shuffled(req.conds, hash(req.conds.join("+")))[0]);

/** The advisor who asks for a request: the advisor of its asked condition. (With the first condition's advisor, two
 *  advisors asked three requests in four.) */
export const asker = (g, req) => askedCondition(g, req).advisor;

/** The request in one sentence, in the voice of its advisor and without a figure: «El Cartógrafo (Explorador) quiere un
 *  punto nuevo en su mapa: «Busca un hexágono en alto y con renta por encima de la media.»». With the player's favor
 *  with that advisor (`level`, favor.js), the advisor opens with another sentence (E402). */
export function requestText(g, req, level = 0) {
  const adv = asker(g, req);
  const lead = t(`game.req.lead${level || ""}.${adv}`, { role: t(`adv.${adv}.role`), area: t(`adv.${adv}.name`) });
  return t("game.req.asks", { lead, conds: askList(req.conds.map((id) => g.byId.get(id))) });
}

/** The conditions as the advisor asks for them, joined: «en alto, muy seco y con castillo». The game's diary says a
 *  request met with it too. */
export function askList(conds) {
  const parts = conds.map(askText);
  return parts.length > 1 ? t("game.req.and", { a: parts.slice(0, -1).join(", "), b: parts.at(-1) }) : parts[0];
}

/** The communities with the most hexes that meet the request (states.json `community`, from INE table 69962, in
 *  world.json's order), every one of them on a tie, in states order: [{code, name, n}]. */
export function hintCommunities(g, req, states) {
  const by = new Map();
  for (const s of states) if (s.community?.code && !by.has(s.community.code)) by.set(s.community.code, { ...s.community, n: 0 });
  for (const cell of g.answers(req)) {
    const c = states[g.owner[cell]]?.community;
    if (c?.code) by.get(c.code).n++;
  }
  const top = Math.max(0, ...[...by.values()].map((c) => c.n));
  return top ? [...by.values()].filter((c) => c.n === top).map(({ code, name, n }) => ({ code, name, n })) : [];
}

/** The advisor's hint, without a figure: «Pista del Cartógrafo: busca en el País Vasco; es la comunidad con más
 *  hexágonos que lo cumplen.» Every community in a tie is named, joined with «o». The names are the ones a sentence
 *  uses, with their article and in English in English (`expedicion.community.<INE code>`, the expeditions' table), not
 *  states.json's labels. */
export function hintText(g, req, states) {
  const top = hintCommunities(g, req, states);
  if (!top.length) return "";
  const names = top.map((c) => t(`expedicion.community.${c.code}`));
  const where = new Intl.ListFormat(lang(), { type: "disjunction" }).format(names);
  return t(top.length > 1 ? "game.req.hintTie" : "game.req.hint", { role: t(`adv.${asker(g, req)}.role`), where });
}

/** How many requests of the pool each advisor asks for: {advisor: n}. Each request comes up once per cycle of
 *  pool.length days, so this is also how often each one asks. */
export function askerShare(g) {
  const out = Object.fromEntries(ADVISORS.map((a) => [a, 0]));
  for (const req of g.pool) out[asker(g, req)]++;
  return out;
}

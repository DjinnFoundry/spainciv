// The rules of «Pon tu parque» that need no DOM (ext/parque/index.js draws; tests/test_parque_js.py runs this in node;
// DECISIONS A237, E536, E537). parque.json is described in docs/DATA_CONTRACTS.md.
//
//   the lens: per land hex, the share of its sampled land that MITECO puts in class Máxima for the chosen technology,
//     a whole per cent, the figure the game compares.
//   the game (a convention of ours, `rule` in parque.json): hex j beats hex i when its resource is ≥ and its % Máxima
//     ≤, better on one at least; both as displayed (wind to one decimal, irradiation and % whole). Hexes missing
//     either are out. The frontier is the hexes nobody beats. No weights, no composite score.
//   the card: one rounded figure per sentence (approx.js, A128/A129); the exact figures go in the fold.
import { t, lang as uiLang } from "../../i18n.js";
import { approx, approxPct, num, word, about } from "../../approx.js";
import { fixed, int, withPct } from "../../format.js";

export const TECHS = ["eolica", "solar"];
export const RESOURCE = { eolica: "wind_speed", solar: "solar_ghi" };
export const MW_LENS = "renewables_mw";
export const LENS_IDS = [RESOURCE.eolica, RESOURCE.solar, MW_LENS];
const DECIMALS = { eolica: 1, solar: 0 }; // the resource as the lenses show it
const MAXIMA = 0; // the class MITECO calls «no recomendado»
const MOSTLY = 50; // a % Máxima above this is «most of this land»
const N = 5;

const lang = () => String(uiLang()).slice(0, 2);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const whole = (share) => share < 1 && about(100 * share) === 100; // a share that would round to «cerca del 100 %»

/** The five counts of row k of parque.json, Máxima first. */
export const countsAt = (doc, tech, k) => doc.counts[tech].slice(k * N, (k + 1) * N);

/** cell → its row in parque.json (its index in `cells`, the land hexes: hex.js landCells, DECISIONS A467), for the
 *  hexes with points: a land hex without any is not in the file's sample. */
export function cellIndex(doc, cells) {
  const out = new Map();
  cells.forEach((c, k) => { if (TECHS.some((tech) => countsAt(doc, tech, k).some(Boolean))) out.set(c, k); });
  return out;
}

/** The whole per cent of the counts in class Máxima (the lens's figure); null without points. */
export function maximaPct(counts) {
  const n = counts.reduce((a, b) => a + b, 0);
  return n ? Math.round((100 * counts[MAXIMA]) / n) : null;
}

/** The lens's values for a technology: maximaPct per land hex (`cells`, the file's rows), null elsewhere. */
export function lensValues(doc, cells, tech, size) {
  const out = new Array(size).fill(null);
  cells.forEach((c, k) => { out[c] = maximaPct(countsAt(doc, tech, k)); });
  return out;
}

/** A resource as the lens shows it (wind to 0.1 m/s, irradiation to the kWh/m²); null stays null. */
export const shown = (tech, v) => (v == null ? null : +v.toFixed(DECIMALS[tech]));

/** The players of the game: {cell, r, s} of every hex with both a resource and a % Máxima, as displayed. */
export function players(pct, resource, tech) {
  const out = [];
  for (let c = 0; c < pct.length; c++) {
    const r = shown(tech, resource[c]);
    if (pct[c] != null && r != null) out.push({ cell: c, r, s: pct[c] });
  }
  return out;
}

const beats = (q, p) => q.r >= p.r && q.s <= p.s && (q.r > p.r || q.s < p.s);

/** The order the panel lists players in: most resource first, then least % Máxima, then cell. */
export const byResource = (a, b) => b.r - a.r || a.s - b.s || a.cell - b.cell;

/** The players that beat p, byResource. */
export const beaters = (all, p) => all.filter((q) => beats(q, p)).sort(byResource);

/** The cells nobody beats, ascending. Sorted by resource, a hex is on the frontier when its % is the lowest among the
 *  hexes of its own resource and lower than every % of the hexes with more resource. */
export function frontier(all) {
  const sorted = [...all].sort((a, b) => b.r - a.r || a.s - b.s);
  const out = [];
  let best = Infinity; // the lowest % among the hexes with more resource
  for (let i = 0; i < sorted.length;) {
    let j = i;
    while (j < sorted.length && sorted[j].r === sorted[i].r) j++;
    const low = sorted[i].s; // the group's lowest %
    if (low < best) for (let k = i; k < j && sorted[k].s === low; k++) out.push(sorted[k].cell);
    best = Math.min(best, low);
    i = j;
  }
  return out.sort((a, b) => a - b);
}

/** {below, above, total}: how many players have less, and more, of the resource than r. */
export function rank(all, r) {
  let below = 0, above = 0;
  for (const q of all) {
    if (q.r < r) below++;
    else if (q.r > r) above++;
  }
  return { below, above, total: all.length };
}

// --- the card's sentences ------------------------------------------------------------------------------------------

/** A figure with a unit, rounded as people say it, in digits: «más de 7», «unos 1800», «0,4». */
export function rough(x, l = lang()) {
  if (x > 0 && x < 1) return num(Math.round(x * 10) / 10, 1, l);
  const v = about(x);
  return word(v, x, l) + num(v, null, l);
}

/** The resource sentence: «Aquí el viento sopla a más de 7 m/s.» */
export const resourceLine = (tech, r) => t(`parque.res.${tech}`, { v: rough(r) });

/** Where the resource stands among Spain's hexes: «Sopla más que en casi el 90 % de los hexágonos de España.», or the
 *  share that has more when that is the larger; none, or nearly all, said in words. */
export function rankLine(tech, { below, above, total }) {
  if (!above) return t(`parque.rank.top.${tech}`);
  const more = below >= above, share = (more ? below : above) / total;
  if (whole(share)) return t(`parque.rank.${more ? "nearlyTop" : "nearlyBottom"}.${tech}`);
  return cap(t(`parque.rank.${more ? "more" : "less"}.${tech}`, { share: approxPct(share, lang()) }));
}

/** How much of the hex's land the Ministry discourages: «El Ministerio desaconseja casi el 60 % de este suelo para un
 *  parque eólico.», none, nearly all or all of it. */
export function sensitivityLine(tech, counts) {
  const n = counts.reduce((a, b) => a + b, 0), m = counts[MAXIMA];
  if (!m) return t("parque.sens.none");
  if (m === n) return t(`parque.sens.all.${tech}`);
  if (whole(m / n)) return t(`parque.sens.most.${tech}`);
  return t(`parque.sens.some.${tech}`, { share: approxPct(m / n, lang()) });
}

/** The class with most points (ties to the more sensitive): «Lo que más hay aquí es sensibilidad baja.» */
export function dominantLine(counts) {
  const k = counts.indexOf(Math.max(...counts));
  return t("parque.dominant", { cls: t(`parque.cls.${k}`) });
}

/** The game's verdict: on the frontier, one hex is a better site, or about how many. A hex on the frontier with most
 *  of its land in Máxima (`share`, its whole %) is there only for its resource, and the sentence says so: `top` when no
 *  hex has more of the resource, otherwise every hex with more has more discouraged land. */
export function verdictLine(tech, beatenBy, { share = 0, top = false } = {}) {
  if (!beatenBy) return share > MOSTLY ? t(`parque.verdict.${top ? "onlyTop" : "onlyMore"}.${tech}`) : t("parque.verdict.frontier");
  if (beatenBy === 1) return t("parque.verdict.one");
  return cap(t("parque.verdict.many", { n: approx(beatenBy, lang()) }));
}

/** A player's figures as the panel lists them, as the lenses show them: «1938 kWh/m² · 5 %», «9,2 m/s · 51 %». */
export const figures = (tech, { r, s }) =>
  t(`parque.figs.${tech}`, { v: tech === "eolica" ? fixed(r, DECIMALS.eolica) : int(r), pct: withPct(int(s)) });

/** What is already built in the hex, from the renewables_mw lens; `partial`, a province where the list is short. */
export function builtLines(mw, partial) {
  const out = [mw == null ? t("parque.built.none") : t("parque.built.some", { mw: rough(mw) })];
  if (partial) out.push(t("parque.built.partial"));
  return out;
}

// --- the link and the stored best site --------------------------------------------------------------------------

/** `#parque=` value → {tech, cell}: «eolica», «solar», «solar-1234»; anything else, or a cell `ok` refuses, is
 *  null (the default). */
export function parseHash(v, ok = () => true) {
  const m = /^(eolica|solar)(?:-(\d{1,7}))?$/.exec(String(v ?? ""));
  if (!m) return null;
  const cell = m[2] == null ? null : +m[2];
  return { tech: m[1], cell: cell != null && ok(cell) ? cell : null };
}

export const formatHash = ({ tech, cell }) => (cell == null ? tech : `${tech}-${cell}`);

/** The stored best sites, {eolica?: cell, solar?: cell}, keeping only whole cells `ok` accepts. */
export function cleanBest(raw, ok = () => true) {
  const out = {};
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return out;
  for (const tech of TECHS) {
    const c = raw[tech];
    if (Number.isInteger(c) && c >= 0 && ok(c)) out[tech] = c;
  }
  return out;
}

/** Whether `cell` is a better site than `stored`: fewer hexes beat it or, as many, less of its land is in Máxima
 *  (`share`), so among the unbeaten the stored site moves to the low-sensitivity end of the frontier; on a full tie
 *  the stored one stays. */
export function better(beatenBy, cell, stored, share = () => 0) {
  if (stored == null) return true;
  if (cell === stored) return false;
  const a = beatenBy(cell), b = beatenBy(stored);
  return a < b || (a === b && share(cell) < share(stored));
}

/** The fold's sample: {n points, km² they stand for} at `stepKm` between points. */
export const sample = (counts, stepKm) => {
  const n = counts.reduce((a, b) => a + b, 0);
  return { n, km2: Math.round(n * stepKm * stepKm) };
};

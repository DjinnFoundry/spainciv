// The names panel's rules, without the DOM (ext/nombres/index.js draws them; tests/test_nombres_js.py runs them in
// node): the views of both lenses, a typed name written the way INE writes it, what a hex's tooltip says, the
// communities and provinces ranked, the panel's sentence and the trajectory of one name.
//
// nombres_bebes.json (pipeline/build/spain_nombres.py): {years, status, names, spain: {year: {sex: {total, top: [[i,
// count]]}}}, communities: {year: {code: {sex: {total|null, top: [[i, count|null]]|null}}}}, errata, community_names,
// community_provinces, categories: {sex: [...]}, views: {"2025-m": {community: category|null}}};
// nombres_decadas.json: {date, periods: [{id, from?, to, label, when, short}], names, spain: {sex: {period: {cohort, top: [[i, count, ‰×10]]}}}, provinces:
// {code: {sex: {period: …}}}, abroad: {sex: {period: …}}, views: {"1970-f": {heading, categories, by_province}}, quiz}.
import { normalize as surname } from "../apellidos/model.js";
import { approxPct } from "../../approx.js";

export const BABY = "nombre_bebes", DECADE = "nombre_decada";
export const LENS_IDS = [BABY, DECADE];
export const SEXES = ["m", "f"];
export const DEFAULT_SEX = "m"; // boys first, INE's order (pipeline/build/spain_nombres.py DEFAULT_SEX)
export const DEFAULT_PERIOD = "2010"; // the latest complete decade (spain_nombres.DEFAULT_PERIOD)
export const QUIZ = "decada"; // the hash value that opens «¿De qué década?»
export const MAX_LENGTH = 40; // characters a visitor or a link may type
export const PERMILLE_SCALE = 10; // nombres_decadas.json stores ‰ as whole tenths
// The panel's sentence leaves out places this small, whose first name's share swings from year to year (Ceuta and
// Melilla have 300 to 900 births of each sex a year); the rankings keep them, marked. Our convention (DECISIONS E600).
export const MIN_BIRTHS = 1000; // births of the sex in the community and year
export const MIN_COHORT = 1000; // people of the sex born in the province in the period (the cohort, approximate)
export const INE_APP = "https://www.ine.es/tnombres/inicio.do"; // INE's search of any name (a form: no deep link)
const PARTICLES = /(^| )(?:DE LAS|DE LOS|DE LA|DEL|DE)(?= )/g;

/** A name as INE writes it (nota_nombres.pdf): capitals without accents or diaeresis, Ñ, Ç and the apostrophe kept,
 *  hyphens and dots out, and the particles of a compound name dropped (de, del, de la, de las, de los): "María del
 *  Carmen" → "MARIA CARMEN". A name that is only a particle stays as it is. */
export function normalize(text) {
  const s = surname(text).replace(/·/g, "");
  const out = s.replace(PARTICLES, "$1").replace(/\s+/g, " ").trim();
  return out || s;
}

/** A typed or linked name, or null for an empty or overlong one. */
export function parseName(value) {
  const s = normalize(value);
  return s && s.length <= MAX_LENGTH ? s : null;
}

// --- views ---------------------------------------------------------------------------------------------------------

export const viewKey = (unit, sex) => `${unit}-${sex}`;

/** "2025-f" → {unit: "2025", sex: "f"}, or null. */
export function splitView(key) {
  const m = /^([a-z0-9]+)-([mf])$/.exec(String(key ?? ""));
  return m ? { unit: m[1], sex: m[2] } : null;
}

export const babyDefault = (doc) => viewKey(doc.years.at(-1), DEFAULT_SEX);
export const decadeDefault = () => viewKey(DEFAULT_PERIOD, DEFAULT_SEX);

/** Whether `doc` has the view `key`: one of its own, so "constructor" or "__proto__" in a link is none. */
export const hasView = (doc, key) => !!doc?.views && Object.hasOwn(doc.views, key) && splitView(key) != null;

/** The lens a hash value names: BABY for a year view the file has, DECADE for a period view, null otherwise. */
export function lensOfView(key, babies, decades) {
  if (hasView(babies, key)) return BABY;
  if (hasView(decades, key)) return DECADE;
  return null;
}

/** The INE code of each hex's province, or null off the land (`states`: world.json's, with their fips). */
export const provinceOfCell = (owner, states) => Array.from(owner, (o) => (o >= 0 ? states[o]?.fips ?? null : null));

/** province code → community code. */
export function communityOf(doc) {
  const out = {};
  for (const [c, provs] of Object.entries(doc.community_provinces)) for (const p of provs) out[p] = c;
  return out;
}

/** The categories and values of a view, for the lens: {categories, values}, and for a period view its heading too. A
 *  fresh array of values per call, so a switch replaces the lens's own. */
export function babyView(doc, key, provOf, commOf) {
  const { sex } = splitView(key);
  const by = doc.views[key];
  return { categories: doc.categories[sex], values: provOf.map((p) => (p == null ? null : by[commOf[p]] ?? null)) };
}

export function decadeView(doc, key, provOf) {
  const v = doc.views[key];
  return { heading: v.heading, categories: v.categories, values: provOf.map((p) => (p == null ? null : v.by_province[p] ?? null)) };
}

// --- the newborns ----------------------------------------------------------------------------------------------------

/** A community's list of a view: {total, top: [[name, count|null]]} or null where INE's file gets the list wrong. */
export function communityList(doc, key, code) {
  const { unit, sex } = splitView(key);
  const c = doc.communities[unit]?.[code]?.[sex];
  if (!c?.top) return null;
  return { total: c.total, top: c.top.map(([i, n]) => [doc.names[i], n]) };
}

/** Spain's list of a view: {total, top: [[name, count]]}. */
export function spainList(doc, key) {
  const { unit, sex } = splitView(key);
  const s = doc.spain[unit][sex];
  return { total: s.total, top: s.top.map(([i, n]) => [doc.names[i], n]) };
}

/** Who leads a list: {names, count, share} (several names on a tie; share null without a reliable total or count). */
export function leaderOf(list) {
  if (!list?.top?.length) return null;
  const first = list.top[0][1];
  const names = first == null ? [list.top[0][0]] : list.top.filter(([, n]) => n === first).map(([s]) => s);
  return { names, count: first, share: first != null && list.total ? first / list.total : null };
}

/** The communities of a view by their leader's share, highest first (those without one last, by name):
 *  [{code, name, leader, share, small}], small under MIN_BIRTHS births. `names` maps a community code to its name. */
export function communityRanking(doc, key, names) {
  return Object.keys(doc.views[key]).map((code) => {
    const list = communityList(doc, key, code), l = leaderOf(list);
    return { code, name: names[code] ?? code, leader: l?.names ?? null, share: l?.share ?? null,
             small: list?.total != null && list.total < MIN_BIRTHS };
  }).sort((a, b) => (b.share ?? -1) - (a.share ?? -1) || a.name.localeCompare(b.name, "es"));
}

/** The panel's sentence for a newborn view: the community of MIN_BIRTHS births or more where the first name carries the
 *  largest share, with one rounded figure (approxPct, DECISIONS A129). null when no such community has a share. */
export function babySentence(doc, key, names, lang) {
  const top = communityRanking(doc, key, names).find((r) => r.share != null && !r.small && r.leader.length === 1);
  if (!top) return null;
  const { unit, sex } = splitView(key);
  return { name: top.leader[0], pct: approxPct(top.share, lang), community: top.name, year: unit, sex };
}

/** The lines of a community's hex in a newborn view: {top: [[name, count|null]] × 3, leader, oneIn, listMissing,
 *  totalMissing}. oneIn is the n of "1 of n" (births ÷ the first name's count), null without a total or a tie. */
export function babyTip(doc, key, code) {
  const list = communityList(doc, key, code);
  if (!list) return { listMissing: true };
  const l = leaderOf(list);
  const tie = l.names.length > 1;
  return { top: list.top.slice(0, 3), leader: l.names, tie, oneIn: l.share && !tie ? Math.round(1 / l.share) : null,
           totalMissing: list.total == null };
}

// --- by period of birth ----------------------------------------------------------------------------------------------

/** A ranked list of nombres_decadas.json as [[name, count, ‰]] with its cohort. */
export function ranked(doc, r) {
  return r ? { cohort: r.cohort, top: r.top.map(([i, n, p]) => [doc.names[i], n, p / PERMILLE_SCALE]) } : null;
}

export const provinceList = (doc, key, code) => {
  const { unit, sex } = splitView(key);
  return ranked(doc, doc.provinces[code]?.[sex]?.[unit]);
};
export const spainPeriod = (doc, key) => {
  const { unit, sex } = splitView(key);
  return ranked(doc, doc.spain[sex][unit]);
};
export const abroadPeriod = (doc, key) => {
  const { unit, sex } = splitView(key);
  return ranked(doc, doc.abroad[sex][unit]);
};

/** The names sharing a period list's first count (one unless they tie). */
export const provinceLeader = (list) => (list?.top.length ? list.top.filter((r) => r[1] === list.top[0][1]).map((r) => r[0]) : []);

/** The provinces of a period view by their first name's ‰, highest first: [{code, name, leader, permille, small}],
 *  small under MIN_COHORT people. */
export function provinceRanking(doc, key, names) {
  return Object.keys(doc.provinces).map((code) => {
    const l = provinceList(doc, key, code);
    return { code, name: names[code] ?? code, leader: provinceLeader(l), permille: l.top[0][2], small: l.cohort < MIN_COHORT };
  }).sort((a, b) => b.permille - a.permille || a.name.localeCompare(b.name, "es"));
}

/** The panel's sentence for a period view: the province of MIN_COHORT people or more where the first name is most
 *  frequent, with one rounded figure (its share, approxPct) and the period's `when` («antes de 1930», «en los años
 *  70»). */
export function decadeSentence(doc, key, names, lang) {
  const top = provinceRanking(doc, key, names).find((r) => !r.small && r.leader.length === 1);
  if (!top) return null;
  const { unit, sex } = splitView(key);
  return { name: top.leader[0], pct: approxPct(top.permille / 1000, lang), province: top.name, period: unit,
           when: period(doc, unit)?.when ?? unit, sex };
}

/** A period by its id: {id, from?, to, label, when, short}. */
export const period = (doc, id) => doc.periods.find((p) => p.id === id) ?? null;

// --- one name ----------------------------------------------------------------------------------------------------------

/** Every name of both files, once, alphabetically (the search's suggestions). */
export function suggestions(babies, decades) {
  return [...new Set([...(babies?.names ?? []), ...(decades?.names ?? [])])].sort((a, b) => a.localeCompare(b, "es"));
}

/** Where a name is in the lists INE publishes, per sex: {sex: {years: [{year, rank, count}], periods: [{period, rank,
 *  permille}], communities: [{year, code}], provinces: [{period, code}]}} for each sex it appears under; {} when it is
 *  in none (INE's application has the rest). Ties lead together. */
export function trajectory(babies, decades, name) {
  const out = {};
  const get = (sex) => (out[sex] ??= { years: [], periods: [], communities: [], provinces: [] });
  if (babies) {
    const i = babies.names.indexOf(name);
    if (i >= 0) {
      for (const y of babies.years) {
        for (const sex of SEXES) {
          const k = babies.spain[y][sex].top.findIndex((r) => r[0] === i);
          if (k >= 0) get(sex).years.push({ year: y, rank: k + 1, count: babies.spain[y][sex].top[k][1] });
          for (const code of Object.keys(babies.communities[y])) {
            if (leaderOf(communityList(babies, viewKey(y, sex), code))?.names.includes(name)) get(sex).communities.push({ year: y, code });
          }
        }
      }
    }
  }
  if (decades) {
    const i = decades.names.indexOf(name);
    if (i >= 0) {
      for (const p of decades.periods) {
        for (const sex of SEXES) {
          const s = decades.spain[sex][p.id];
          const k = s.top.findIndex((r) => r[0] === i);
          if (k >= 0) get(sex).periods.push({ period: p.id, rank: k + 1, permille: s.top[k][2] / PERMILLE_SCALE });
          for (const code of Object.keys(decades.provinces)) {
            if (provinceLeader(provinceList(decades, viewKey(p.id, sex), code)).includes(name)) get(sex).provinces.push({ period: p.id, code });
          }
        }
      }
    }
  }
  return out;
}

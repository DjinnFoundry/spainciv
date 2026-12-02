// The surnames panel's rules, without the DOM (ext/apellidos/index.js draws them; tests/test_apellidos_js.py runs them
// in node): a typed surname written the way INE writes it, the ‰ each hex shows for a surname, what a province's
// tooltip says about it, the link to INE's own table, where a surname is in the top fifty and the provinces table.
//
// apellidos.json (pipeline/build/spain_apellidos.py): {population, spain: {top10_share, top}, provinces: {code: {name,
// population, top: [[surname, count, ‰]] × 50, top10_share, characteristic: {name, permille, ratio}}}};
// apellidos_espana.json: {population, rows: [[surname, first, second|null, both|null]]}, in INE's order.

/** The three lenses, in the order of lenses.json. */
export const LEADER = "apellido_frecuente", TEN = "apellidos_diez", YOURS = "apellido";
export const LENS_IDS = [LEADER, TEN, YOURS];
export const DEFAULT = "GARCIA"; // the surname of «Tu apellido» in lenses.json
export const MAX_LENGTH = 40; // characters a visitor or a link may type, before INE's width cuts them
// INE stores a surname in 25 characters and cuts longer ones: its list has FERNANDEZ DE VILLAVICENCI and ALVAREZ DE LAS
// ASTURIAS B, and its application finds FERNANDEZ DE VILLAVICENCI but has no one called FERNANDEZ DE VILLAVICENCIO.
export const INE_WIDTH = 25;

/** A surname as INE writes it: in capitals, without accents or diaeresis (Ñ and Ç kept), the apostrophe and the middle
 *  dot of NEL·LO kept, hyphens as spaces, dots and anything else left out, spaces collapsed. "García-Núñez" →
 *  "GARCIA NUÑEZ", "Argüelles" → "ARGUELLES", "d'Acosta" → "D'ACOSTA". */
export function normalize(text) {
  return String(text ?? "")
    .toLocaleUpperCase("es")
    .replace(/[’`´]/g, "'")
    .replace(/Ñ/g, "\u0001").replace(/Ç/g, "\u0002")
    .normalize("NFD").replace(/\p{M}/gu, "")
    .replace(/\u0001/g, "Ñ").replace(/\u0002/g, "Ç")
    .replace(/[-‐‑–—_]/g, " ")
    .replace(/[^A-ZÑÇ'· ]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** A typed or linked surname as INE stores it, cut to INE_WIDTH ("Fernández de Villavicencio" →
 *  "FERNANDEZ DE VILLAVICENCI"), or null for an empty or overlong one. */
export function parseSurname(value) {
  const s = normalize(value);
  return s && s.length <= MAX_LENGTH ? s.slice(0, INE_WIDTH).trimEnd() : null;
}

/** The decimals that show `x` with `digits` significant figures, at least `min`: a surname of 24 people is 0,00049 ‰
 *  of Spain's residents, not 0,000 ‰. */
export function decimalsFor(x, digits = 2, min = 1) {
  if (!(x > 0) || !Number.isFinite(x)) return min;
  return Math.max(min, digits - 1 - Math.floor(Math.log10(x)));
}

/** The INE code of each hex's province, or null off the land (`states`: world.json's, with their fips). */
export function provinceOfCell(owner, states) {
  return Array.from(owner, (o) => (o >= 0 ? states[o]?.fips ?? null : null));
}

/** Where `surname` is in a province's fifty: {rank, count, permille}, or null outside them. */
export function inProvince(p, surname) {
  const k = p.top.findIndex((r) => r[0] === surname);
  return k < 0 ? null : { rank: k + 1, count: p.top[k][1], permille: p.top[k][2] };
}

/** The ‰ each hex shows for `surname`: its province's, null where the surname is not among the province's fifty and
 *  off the land. A fresh array, so a switch replaces the lens's `values`. */
export function valuesFor(doc, surname, provOf) {
  const by = {};
  for (const [code, p] of Object.entries(doc.provinces)) by[code] = inProvince(p, surname)?.permille ?? null;
  return provOf.map((code) => (code == null ? null : by[code] ?? null));
}

/** How many times a ‰ is the surname's ‰ in Spain, or null without Spain's. */
export const ratio = (permille, spainPermille) => (spainPermille > 0 ? permille / spainPermille : null);

/** Spain's figures of `surname`: {rank, first, second, both, permille} from the national list (`index` from
 *  nationalIndex), or null when it is not in that list (INE's download holds surnames of 20 people or more; its
 *  application, those of 5 or more). */
export function spainFigures(national, index, surname) {
  const k = index.get(surname);
  if (k == null) return null;
  const [, first, second, both] = national.rows[k];
  return { rank: k + 1, first, second, both, permille: (first * 1000) / national.population };
}

/** surname → its row in the national list. */
export const nationalIndex = (national) => new Map(national.rows.map((r, k) => [r[0], k]));

/** Spain's figures of `surname` from apellidos.json's hundred alone: {rank, first, permille}, or null outside them. */
export function spainTopFigures(doc, surname) {
  const k = doc.spain.top.findIndex((x) => x[0] === surname);
  return k < 0 ? null : { rank: k + 1, first: doc.spain.top[k][1], permille: doc.spain.top[k][2] };
}

/** Spain's ‰ of `surname` from apellidos.json alone (its hundred), or null. */
export function spainFromDoc(doc, surname) {
  const r = doc.spain.top.find((x) => x[0] === surname);
  return r ? r[2] : null;
}

/** What a province's tooltip says about `surname`: {in: true, rank, permille} when it is among the fifty, else
 *  {in: false, last, lastPermille}: the fiftieth, whose ‰ is an upper bound for the surname there. */
export function tipLine(p, surname) {
  const hit = inProvince(p, surname);
  if (hit) return { in: true, rank: hit.rank, permille: hit.permille };
  const last = p.top[p.top.length - 1];
  return { in: false, last: last[0], lastPermille: last[2] };
}

/** Whether INE's application takes the surname in a link: it refuses an apostrophe (O'BRIEN) in one. */
export const ineDirect = (surname) => !surname.includes("'");

/** INE's table of one surname by province of residence, in the page's language (L=0 Spanish, L=1 English); the
 *  application writes the middle dot as a space (NEL·LO → NEL LO). For a surname it refuses in a link, its search form. */
export function ineLink(surname, lang) {
  const L = lang === "es" ? 0 : 1;
  if (!ineDirect(surname)) return `https://www.ine.es/apellidos/formGeneral.do?L=${L}&vista=1&orig=ine`;
  return `https://www.ine.es/apellidos/formGeneralresult.do?L=${L}&vista=1&orig=ine&cmb3=99&cmb6=${encodeURIComponent(surname.replace(/·/g, " "))}`;
}

/** The provinces where `surname` is among the fifty, by ‰ from the highest: [{code, name, rank, permille, ratio}]
 *  (ratio null without Spain's ‰), and the codes of the rest. */
export function provincesOf(doc, surname, spainPermille) {
  const inside = [], outside = [];
  for (const [code, p] of Object.entries(doc.provinces)) {
    const hit = inProvince(p, surname);
    if (hit) inside.push({ code, name: p.name, rank: hit.rank, permille: hit.permille, ratio: ratio(hit.permille, spainPermille) });
    else outside.push(code);
  }
  inside.sort((a, b) => b.permille - a.permille || a.name.localeCompare(b.name));
  return { inside, outside };
}

/** The surnames the search suggests: every one of the provinces' fifty and Spain's hundred, once, alphabetically. */
export function suggestions(doc) {
  const all = new Set(doc.spain.top.map((r) => r[0]));
  for (const p of Object.values(doc.provinces)) p.top.forEach((r) => all.add(r[0]));
  return [...all].sort((a, b) => a.localeCompare(b, "es"));
}

/** Spain's figure of the «Lo llevan» column: Σ of each province's most frequent surname's count ÷ the provinces'
 *  residents, from the same table. */
export function spainShare(doc) {
  const provs = Object.values(doc.provinces);
  const people = provs.reduce((s, p) => s + p.population, 0);
  return people > 0 ? provs.reduce((s, p) => s + p.top[0][1], 0) / people : null;
}

/** The table of provinces, sorted by `key` ("name", "leader", "share", "characteristic" or "ten"), `dir` 1 or -1:
 *  [{code, name, leader, leaderPermille, share, characteristic, ratio, ten}]; `share` is the leader's ‰ ÷ 1000: the
 *  share of the province's residents (Censo anual on 1 January) whose first surname is its most frequent. */
export const SORTS = ["name", "leader", "share", "characteristic", "ten"];
export function provinceRows(doc, key = "name", dir = 1) {
  const rows = Object.entries(doc.provinces).map(([code, p]) => ({
    code, name: p.name, leader: p.top[0][0], leaderPermille: p.top[0][2], share: p.top[0][2] / 1000,
    characteristic: p.characteristic.name,
    ratio: p.characteristic.ratio, ten: p.top10_share,
  }));
  const by = { name: (r) => r.name, leader: (r) => r.leader, share: (r) => r.share, characteristic: (r) => r.ratio,
    ten: (r) => r.ten }[key] ?? ((r) => r.name);
  return rows.sort((a, b) => {
    const x = by(a), y = by(b);
    const c = typeof x === "string" ? x.localeCompare(y, "es") : x - y;
    return dir * c || a.name.localeCompare(b.name, "es");
  });
}

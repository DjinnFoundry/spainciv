// The rules of the panel «Cazador y presa» (web/js/ext/cazador/index.js) on cazador_presa.json
// (pipeline/build/spain_cazador.py, docs/DATA_CONTRACTS.md): provinces in world.json's `states` order, so province k
// is the hexes whose owner is k. Pure functions, tested in node (tests/test_cazador_js.py).
import { t } from "../../i18n.js";
import { int } from "../../format.js";
import { approx } from "../../approx.js";

export const SPECIES = ["conejo", "corzo", "jabali"]; // a harvest lens and an atlas lens each
export const TABLE = ["conejo", "corzo", "jabali", "ciervo", "gamo"]; // the fold's columns
export const PER_KM2 = 100; // the harvest lenses count per 100 km² (spain_cazador.PER_KM2)

/** Animals of `sp` hunted per PER_KM2 km² in a province row; null without a figure. */
export const perArea = (row, sp) => (row?.[sp] == null ? null : (row[sp] / row.km2) * PER_KM2);

/** The province (index) where most of `sp` was hunted per PER_KM2 km², and that figure; the first in `states` order
 *  on a tie; null when no province has a figure. */
export function top(doc, sp) {
  let best = null;
  doc.harvest.provinces.forEach((row, k) => {
    const v = perArea(row, sp);
    if (v != null && (best == null || v > best.value)) best = { k, value: v };
  });
  return best;
}

/** «Donde más conejos se cazan entre las provincias con cifra: Madrid, más de 6000 por cada 100 km².»: one rounded
 *  figure (approx.js, A129); the provinces the sheet leaves blank are not in the running, and the line says so. */
export function topLine(doc, sp, names, lang) {
  const best = top(doc, sp);
  return best ? t(`cazador.top.${sp}`, { place: names[best.k], n: approx(best.value, lang) }) : "";
}

/** The atlas lens of `sp`: shares 0..1 per hex (null off the land) and Spain's, the plain mean of the land hexes
 *  (national_basis "hexes", as the fauna lenses of lenses.json). */
export function atlasValues(doc, sp, owner) {
  const values = doc.atlas[sp].values.map((v) => (v == null ? null : v / 100));
  let sum = 0, n = 0;
  values.forEach((v, i) => { if (v != null && owner[i] >= 0) { sum += v; n++; } });
  return { values, national: n ? Math.round((sum / n) * 1e4) / 1e4 : null };
}

/** How a predator lens and a prey's atlas meet, in land hexes: `predator` with the predator's value above 0 (EEA
 *  squares, 2013-2018), `both` of those with the prey's atlas share above 0 (2007 squares, whole percents), and the same
 *  share over the whole map: `prey` of the `land` hexes. Counts of hexes, never of animals. */
export function overlap(predatorValues, doc, sp, owner) {
  const atlas = doc.atlas[sp].values;
  const out = { predator: 0, both: 0, land: 0, prey: 0 };
  owner.forEach((o, i) => {
    if (o < 0) return;
    const has = atlas[i] > 0, hunts = predatorValues[i] > 0;
    out.land++;
    if (has) out.prey++;
    if (hunts) out.predator++;
    if (has && hunts) out.both++;
  });
  return out;
}

/** A count of the fold's table: the number, or «sin dato» for a blank. */
export const cell = (v) => (v == null ? t("cazador.noData") : int(v));

/** The fold's rows: {name, km2, counts} of each province with a row, by name; then the provinces with no row. */
export function foldRows(doc, names, locale) {
  const rows = doc.harvest.provinces.map((row, k) => ({ name: names[k], row }));
  const by = (a, b) => a.name.localeCompare(b.name, locale);
  return { rows: rows.filter((r) => r.row).sort(by), missing: rows.filter((r) => !r.row).sort(by).map((r) => r.name) };
}

/** The releases line: what the yearbook says was released for hunting, beside the rabbits hunted. */
export function releasedLine(doc) {
  const { released, hunted } = doc.harvest.spain;
  return t("cazador.released", { conejo: int(released.conejo), corzo: int(released.corzo), jabali: int(released.jabali),
    hunted: int(hunted.conejo) });
}

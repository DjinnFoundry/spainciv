// The municipalities of a map that has vuelta_padron.json (Spain): their hexes and the entries the top bar's search
// lists for them (DECISIONS A460). The names come from world.json (`counties`, loaded with the map), each one's hex and
// residents from vuelta_padron.json, which the search loads on the first keystroke. A municipality is found by its
// nameKeys() (app/search.js), as «Desde tu última visita» (web/js/ext/vuelta) finds its place.
import { nameKeys } from "./search.js";

/** The hexes municipality `county` owns (none for 4311 of Spain's 8132, whose land is in hexes others own). */
export const countyCells = (raw, county) => raw.county.reduce((a, k, c) => (k === county && a.push(c), a), []);

/** One search entry per municipality of `raw.counties` with a hex in `detail` (vuelta_padron.json): {county, name,
 *  keys, province, cell, pop}. `cell` is the hex of its main town and `pop` its residents in the Padrón year of the
 *  file (0 without a figure). The municipalities in `skip` (INE codes: the core of each urban area, which the search
 *  already lists as a city) are left out. */
export function municipalityEntries(raw, detail, skip = new Set()) {
  const province = new Map(raw.states.map((s) => [s.fips, s.name]));
  const out = [];
  raw.counties.forEach((c, k) => {
    const cell = detail?.cell?.[k];
    if (skip.has(c.geoid) || !(cell >= 0)) return;
    out.push({ county: k, name: c.name, keys: nameKeys(c.name), province: province.get(c.geoid.slice(0, 2)) ?? "",
               cell, pop: detail.now?.[k] ?? 0 });
  });
  return out;
}

/** The hexes that show municipality `entry` on the map: those it owns, and its main town's when another owns that. */
export const entryCells = (raw, entry) => [...new Set([...countyCells(raw, entry.county), entry.cell])];

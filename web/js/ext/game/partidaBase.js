// What the diary (diary.js, loaded with the game) checks of a logged «Tres ciudades» game, and how the advisors'
// memories (memoria.js) find a voice line about a place, without loading partida.js, which comes with its tab.
// partida.js re-exports all three, so each has one source.

export const CITIES = 3;
// The advisors tied to the score, by what each one scores (DECISIONS A134): Territorio for Food, Economía for
// Production, Conocimiento for Science, Cultura for Culture, Población for residents. Their order is the `g` move's
// index (A212).
export const ADVISORS = Object.freeze(["land", "economy", "knowledge", "culture", "people"]);

/** The lines of an advisor that speak of a new city, or of a remembered place (memoria.js): a hex, site or area line
 *  whose `place.cell` or `place.cells` lie in its territory, then a province line of its founding hex's province
 *  (`state`, world.json's index). Spain-level lines never. */
export function matchLines(lines, cells, state) {
  const inside = (l) => (l.place?.cell != null && cells.has(l.place.cell)) || (l.place?.cells || []).some((c) => cells.has(c));
  const local = lines.filter((l) => l.level !== "spain" && l.level !== "province" && inside(l));
  const province = lines.filter((l) => l.level === "province" && ((l.place?.states || []).includes(state) || inside(l)));
  return [...local, ...province];
}

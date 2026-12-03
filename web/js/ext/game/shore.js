// The sea and the rivers next to a hex, as both games read them: «Adivina el hexágono» (puzzle.js: its sea and river
// clues) and «Tres ciudades» (partida.js: the entorno, E504). One rule each, so the two games never disagree on what
// «Junto al Ebro» or «en la costa» means (DECISIONS A204): the puzzle names only the great rivers (RIVER_KM), and the
// entorno names a great river whenever one is within ON_KM, so where the puzzle says «Junto al Tajo» so does the entorno.

export const RIVER_KM = 400; // the great rivers: at least this long across Spain's land on the map
export const ON_KM = 12; // a hex is «junto al» a river whose drawn line passes this close to its centre
export const NEAR_KM = 30; // and «a menos de 30 km» of one this close

/** Whether land hex `c` has a sea hex beside it: ocean or coastal water (world.json `water` 1 or 2), not a lake. */
export function touchesSea(grid, water, c) {
  if (water[c]) return false;
  for (let d = 0; d < 6; d++) {
    const j = grid.neighbour(c, d);
    if (j >= 0 && (water[j] === 1 || water[j] === 2)) return true;
  }
  return false;
}

/**
 * The nearest river line to a hex: a memoised (c) => {name, km} | null, null when none passes within NEAR_KM. The
 * lines are world.json's `rivers` (map units are km); with `minKm`, only the rivers with at least that many km over
 * land (`isLand`) take part.
 */
export function riverReach(raw, grid, isLand, { minKm = 0 } = {}) {
  const segs = [], spanish = new Map();
  for (const r of raw.rivers || []) {
    for (let k = 0; k + 3 < r.pts.length; k += 2) {
      const [x1, y1, x2, y2] = r.pts.slice(k, k + 4);
      segs.push({ name: r.name, x1, y1, x2, y2 });
      if (minKm && isLand(grid.cellAt((x1 + x2) / 2, (y1 + y2) / 2))) spanish.set(r.name, (spanish.get(r.name) || 0) + Math.hypot(x2 - x1, y2 - y1));
    }
  }
  const lines = minKm ? segs.filter((s) => (spanish.get(s.name) || 0) >= minKm) : segs;
  const memo = new Map();
  return (c) => {
    if (memo.has(c)) return memo.get(c);
    const x = grid.cx(c), y = grid.cy(c);
    let best = null;
    for (const s of lines) {
      const dx = s.x2 - s.x1, dy = s.y2 - s.y1, len2 = dx * dx + dy * dy;
      const u = len2 ? Math.max(0, Math.min(1, ((x - s.x1) * dx + (y - s.y1) * dy) / len2)) : 0;
      const km = Math.hypot(x - s.x1 - u * dx, y - s.y1 - u * dy);
      if (!best || km < best.km) best = { name: s.name, km };
    }
    const out = best && best.km <= NEAR_KM ? best : null;
    memo.set(c, out);
    return out;
  };
}

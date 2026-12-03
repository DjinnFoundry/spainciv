// The clocks «Sol y reloj» can imagine, for its block «¿Y si cambiamos la hora?» (index.js; DECISIONS E409, E410): the
// six clocks and their names in the URL and the interface, how many land hexes see the sun rise after 9:00 on some
// January day, and the fold «Los seis relojes». No DOM, so tests/test_sun_js.py runs it in node.
//
// Two switches give six clocks: London time or not (the peninsula, the Balearic Islands, Ceuta and Melilla on the
// Canaries' UTC+0) and summer time twice a year, all year or never. The sun does not change, only the clock: each
// hex's sunrises and sunsets are worked out once a year in UTC (`clockCache`) and every clock adds its offsets.
import { OFFICIAL, clockOf, latestJanuarySunriseUTC, sunTimesUTC, zoneOf } from "./solar.js";

const clockOfSeason = (london, season) => Object.freeze({ london, season });
/** The six clocks by their name in the URL (#reloj=londres); the official one is written as no key (""). In the order
 *  of the fold. */
export const CLOCKS = {
  "": OFFICIAL,
  londres: clockOfSeason(true, "change"),
  verano: clockOfSeason(false, "summer"),
  invierno: clockOfSeason(false, "winter"),
  "londres-verano": clockOfSeason(true, "summer"),
  "londres-invierno": clockOfSeason(true, "winter"),
};

/** The clock of the two switches, always the same object of CLOCKS, so two clocks compare with ===. */
export const clockAt = (london, season) => Object.values(CLOCKS).find((c) => c.london === london && c.season === season);

/** A clock's name in the URL: "londres-verano"; "" for the official clock. */
export const clockSlug = (clock) => Object.keys(CLOCKS).find((k) => CLOCKS[k] === clockAt(clock.london, clock.season));

/** The clock a URL names, or null (also for "", the official clock, which a link leaves out). */
export const parseClock = (v) => (v && Object.hasOwn(CLOCKS, String(v)) ? CLOCKS[v] : null);

/** The i18n key of a clock's name: sun.clock.name.oficial, sun.clock.name.londres-verano… */
export const clockKey = (clock) => `sun.clock.name.${clockSlug(clock) || "oficial"}`;

/** 09:00, in minutes after midnight: a sunrise later than this, rounded to the minute, is counted. */
export const NINE = 540;

/** The year's sun of every hex in `points` ([{cell, lat, lon}]), in minutes after 0h UTC: its latest January sunrise
 *  ({minutes, day}) and its sunset on 21 June. */
export function clockCache(points, year) {
  const june = { y: year, m: 6, d: 21 };
  return {
    year, points, june,
    zones: points.map((p) => zoneOf(p.lon)),
    rise: points.map((p) => latestJanuarySunriseUTC(year, p.lat, p.lon)),
    set: points.map((p) => sunTimesUTC(june, p.lat, p.lon).sunset),
  };
}

// The latest of `minutes(i)` over the hexes, compared unrounded: {cell, exact, i}.
function latestOf(cache, minutes) {
  let best = null;
  cache.points.forEach((p, i) => {
    const m = minutes(i);
    if (!best || m > best.exact) best = { cell: p.cell, exact: m, i };
  });
  return best;
}

// Minutes a clock adds to UTC in each zone on a day.
const offsets = (day, clock) => ({ CE: clockOf("CE", day, clock).offset * 60, WE: clockOf("WE", day, clock).offset * 60 });

/** On `clock`: the hexes that see the sun rise after `limit` on some January day (`cells`, the map's cell indices, and
 *  `count`), and the latest January sunrise (`latest`: {cell, minutes, day}). January is winter time on every clock
 *  that changes. */
export function lateMornings(cache, clock, limit = NINE) {
  const off = offsets({ y: cache.year, m: 1, d: 15 }, clock);
  const at = (i) => cache.rise[i].minutes + off[cache.zones[i]];
  const cells = cache.points.filter((_p, i) => Math.round(at(i)) > limit).map((p) => p.cell);
  const best = latestOf(cache, at);
  return { count: cells.length, cells, latest: { cell: best.cell, minutes: Math.round(best.exact), day: cache.rise[best.i].day } };
}

/** The fold «Los seis relojes»: for each clock, in the order of CLOCKS, {slug, clock, count, latest} (lateMornings)
 *  and `sunset`, the latest sunset of 21 June ({cell, minutes}). */
export function clockTable(cache) {
  return Object.entries(CLOCKS).map(([slug, clock]) => {
    const off = offsets(cache.june, clock);
    const best = latestOf(cache, (i) => cache.set[i] + off[cache.zones[i]]);
    return { slug, clock, ...lateMornings(cache, clock), sunset: { cell: best.cell, minutes: Math.round(best.exact) } };
  });
}

// Sunrise, sunset, solar noon and day length on Spain's official clocks, for the lens "Sol y reloj" (index.js), and
// for its quick pick «Cenar con luz» the end of civil twilight and the year's latest sunset.
// No DOM, so tests/test_sun_js.py runs it in node.
//
// The sun: the NOAA solar position equations (NOAA Global Monitoring Laboratory, "Solar Calculation Details",
// https://gml.noaa.gov/grad/solcalc/calcdetails.html, from Jean Meeus, "Astronomical Algorithms"), as NOAA's own
// calculator (https://gml.noaa.gov/grad/solcalc/) evaluates them: sunrise and sunset when the sun's centre is 0.833°
// below a sea-level horizon (refraction and the sun's radius), each time evaluated again at the time first found.
// NOAA gives them as accurate to within a minute between ±72° of latitude; hills, buildings and the hex's height are
// left out.
// The clock: Central European Time (UTC+1) in the peninsula, the Balearic Islands, Ceuta and Melilla; Western European
// Time (UTC+0) in the Canary Islands; summer time (+1 h) by the EU rule (Directive 2000/84/EC), from 01:00 UTC on the
// last Sunday of March to 01:00 UTC on the last Sunday of October. Sunrise and sunset in Spain are always well after
// 01:00 UTC, so the date alone says which offset they read. The rule holds from 1996 (that year and the next the EU's
// directive said the fourth Sunday of October, which both years was the last); from 1981 to 1995 summer time ended
// in September, so days before 1996 are refused rather than shown an hour off.
// Other clocks (DECISIONS E409): every function that gives a clock time takes an optional `clock`, {london, season};
// OFFICIAL, the default, is the clock above. `london` puts the peninsula, the Balearic Islands, Ceuta and Melilla on
// the Canaries' Western European Time; `season` is "change" (summer time on the EU's dates), "summer" or "winter" all
// year. An imagined clock has no legal name, so its abbreviation is "UTC+n".
// Civil dusk: the end of civil twilight, when the sun's centre is geometrically 6° below the horizon (U.S. Naval
// Observatory, "Rise, Set, and Twilight Definitions", https://aa.usno.navy.mil/faq/RST_defs).

const RAD = Math.PI / 180;
const DAY_MIN = 1440;
export const SUN_ZENITH = 90.833; // degrees: the sun's upper edge on the horizon, refraction included
export const CIVIL_ZENITH = 96; // degrees: the sun's centre 6° below the horizon (USNO's civil twilight)

/** The quantities the lens can show, in the order of its switch. */
export const MODES = ["sunset", "sunrise", "day", "noon"];
/** Their names in the URL (#sol=puesta). */
export const MODE_SLUG = { sunset: "puesta", sunrise: "salida", day: "dia", noon: "mediodia" };
const SLUG_MODE = Object.fromEntries(Object.entries(MODE_SLUG).map(([m, s]) => [s, m]));
/** The mode a URL names ("puesta" → "sunset"), or null. */
export const parseMode = (v) => (Object.hasOwn(SLUG_MODE, String(v)) ? SLUG_MODE[v] : null);

// --- dates ---------------------------------------------------------------------------------------------------------

/** The years the clock model holds (see above). */
export const FIRST_YEAR = 1996;
export const LAST_YEAR = 2099;

/** Today in Spain: the date on the peninsula's clocks (Europe/Madrid), whatever the browser's time zone. */
export const spainToday = (date = new Date()) =>
  parseDay(new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit", day: "2-digit" }).format(date));

const daysIn = (y, m) => new Date(Date.UTC(y, m, 0)).getUTCDate();

/** A day from the URL or a date input ("2026-06-21") or null. */
export function parseDay(v) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(v ?? ""));
  if (!m) return null;
  const y = +m[1], mo = +m[2], d = +m[3];
  return y >= FIRST_YEAR && y <= LAST_YEAR && mo >= 1 && mo <= 12 && d >= 1 && d <= daysIn(y, mo) ? { y, m: mo, d } : null;
}

/** "2026-06-21". */
export const isoDay = ({ y, m, d }) => `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;

export const sameDay = (a, b) => a.y === b.y && a.m === b.m && a.d === b.d;

/** The day of the last Sunday of a month. */
function lastSunday(y, m) {
  const last = daysIn(y, m);
  return last - new Date(Date.UTC(y, m - 1, last)).getUTCDay();
}

/** Is the EU's summer time in force on that day (after 01:00 UTC)? */
export function summerTime({ y, m, d }) {
  const k = m * 100 + d;
  return k >= 300 + lastSunday(y, 3) && k < 1000 + lastSunday(y, 10);
}

// --- time zones ----------------------------------------------------------------------------------------------------

/** The official zone of a point in Spain: the Canary Islands (west of 12° W) keep Western European Time. The same
 *  threshold as pipeline/sources/es/hora_oficial.py CANARIAS_WEST_OF; tests/test_consejeros.py keeps the two equal. */
export const zoneOf = (lon) => (lon < -12 ? "WE" : "CE");

/** The ways a clock can treat summer time: the EU's two changes a year, or one offset all year. */
export const SEASONS = ["change", "summer", "winter"];
/** Spain's clock today. */
export const OFFICIAL = Object.freeze({ london: false, season: "change" });
export const isOfficial = (clock) => !clock.london && clock.season === "change";

/** {offset (hours east of UTC), abbr} of a zone on a day: CET / CEST, WET / WEST on the official clock, "UTC+n" on an
 *  imagined one. */
export function clockOf(zone, day, clock = OFFICIAL) {
  const summer = clock.season === "summer" || (clock.season === "change" && summerTime(day));
  const offset = (zone === "WE" || clock.london ? 0 : 1) + (summer ? 1 : 0);
  return { offset, abbr: isOfficial(clock) ? `${zone}${summer ? "S" : ""}T` : `UTC+${offset}` };
}

// --- the sun (NOAA) ------------------------------------------------------------------------------------------------

/** Julian day at 0h UTC of a Gregorian day. */
export function julianDay({ y, m, d }) {
  if (m <= 2) {
    y -= 1;
    m += 12;
  }
  const a = Math.floor(y / 100);
  return Math.floor(365.25 * (y + 4716)) + Math.floor(30.6001 * (m + 1)) + d + 2 - a + Math.floor(a / 4) - 1524.5;
}

/** The sun's declination (degrees) and the equation of time (minutes) at a Julian day. */
export function sunAt(jd) {
  const t = (jd - 2451545) / 36525; // Julian centuries since J2000.0
  const l0 = (((280.46646 + t * (36000.76983 + 0.0003032 * t)) % 360) + 360) % 360; // geometric mean longitude
  const m = 357.52911 + t * (35999.05029 - 0.0001537 * t); // mean anomaly
  const e = 0.016708634 - t * (0.000042037 + 0.0000001267 * t); // orbit eccentricity
  const mr = m * RAD;
  const c = Math.sin(mr) * (1.914602 - t * (0.004817 + 0.000014 * t)) + Math.sin(2 * mr) * (0.019993 - 0.000101 * t)
    + Math.sin(3 * mr) * 0.000289; // equation of centre
  const omega = (125.04 - 1934.136 * t) * RAD;
  const lambda = (l0 + c - 0.00569 - 0.00478 * Math.sin(omega)) * RAD; // apparent longitude
  const e0 = 23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60; // mean obliquity
  const eps = (e0 + 0.00256 * Math.cos(omega)) * RAD; // corrected obliquity
  const decl = Math.asin(Math.sin(eps) * Math.sin(lambda)) / RAD;
  const yy = Math.tan(eps / 2) ** 2, l0r = l0 * RAD;
  const eot = yy * Math.sin(2 * l0r) - 2 * e * Math.sin(mr) + 4 * e * yy * Math.sin(mr) * Math.cos(2 * l0r)
    - 0.5 * yy * yy * Math.sin(4 * l0r) - 1.25 * e * e * Math.sin(2 * mr);
  return { decl, eot: (4 * eot) / RAD };
}

/** Minutes after 0h UTC of `jd` at which the sun's centre reaches `zenith` degrees from the zenith rising (`rising`
 *  true) or setting (false), or crosses the meridian (null): found at local noon's sun, then again at the sun of the
 *  time found. */
function crossing(jd, lat, lon, rising, zenith = SUN_ZENITH) {
  const at = (minutes) => {
    const { decl, eot } = sunAt(jd + minutes / DAY_MIN);
    if (rising == null) return 720 - 4 * lon - eot;
    const la = lat * RAD, de = decl * RAD;
    const cos = Math.cos(zenith * RAD) / (Math.cos(la) * Math.cos(de)) - Math.tan(la) * Math.tan(de);
    const ha = Math.acos(Math.max(-1, Math.min(1, cos))) / RAD; // clamped: no midnight sun or polar night in Spain
    return 720 - 4 * (lon + (rising ? ha : -ha)) - eot;
  };
  return at(at(720 - 4 * lon));
}

/** Solar noon in minutes after 0h UTC of `day` at a longitude (degrees, east +): the latitude plays no part. */
export const noonUTC = (day, lon) => crossing(julianDay(day), 0, lon, null);

/** Sunrise, solar noon and sunset in minutes after 0h UTC of `day`, at latitude / longitude (degrees, east +). */
export function sunTimesUTC(day, lat, lon) {
  const jd = julianDay(day);
  return { sunrise: crossing(jd, lat, lon, true), noon: noonUTC(day, lon), sunset: crossing(jd, lat, lon, false) };
}

/** Every day from `first` to `last`, both included. */
export function daysFrom(first, last) {
  const out = [];
  for (let t = Date.UTC(first.y, first.m - 1, first.d), end = Date.UTC(last.y, last.m - 1, last.d); t <= end; t += 864e5) {
    const d = new Date(t);
    out.push({ y: d.getUTCFullYear(), m: d.getUTCMonth() + 1, d: d.getUTCDate() });
  }
  return out;
}

/** The mean solar noon over `days` at a longitude, in minutes after local midnight on the clock of each day (summer
 *  time where it was in force), unrounded: what «La comida y el sol» (ext/unDia) sets the midday meal against. */
export function meanNoon(days, lon, clock = OFFICIAL) {
  const zone = zoneOf(lon);
  let sum = 0;
  for (const day of days) sum += noonUTC(day, lon) + clockOf(zone, day, clock).offset * 60;
  return sum / days.length;
}

/** meanNoon for many longitudes over the same days. The noon is 720 − 4·lon minus the equation of time on the UTC
 *  clock, so over the days meanNoon + 4·lon is one constant per clock zone (the equation of time barely moves in the
 *  minutes a few degrees shift the noon: thousandths of a minute across the peninsula); each zone's constant is worked
 *  out once, at the first longitude asked there, and every other longitude costs one subtraction. */
export function meanNoonOf(days, clock = OFFICIAL) {
  const base = {};
  return (lon) => {
    const zone = zoneOf(lon);
    base[zone] ??= meanNoon(days, lon, clock) + 4 * lon;
    return base[zone] - 4 * lon;
  };
}

/** The latest sunrise of January of `year` at a place, in minutes after 0h UTC: {minutes, day} (the day of the month).
 *  It falls in the first days of January in Spain, so the first `days` (15) are enough: tests/test_sun_js.py checks
 *  them against the whole month at every land hex in 1996, 2026 and 2099, and at the map's extreme hexes in every year
 *  from 1996 to 2099. */
export function latestJanuarySunriseUTC(year, lat, lon, days = 15) {
  let latest = null;
  for (let d = 1; d <= days; d++) {
    const minutes = crossing(julianDay({ y: year, m: 1, d }), lat, lon, true);
    if (!latest || minutes > latest.minutes) latest = { minutes, day: d };
  }
  return latest;
}

/** The day at a place on Spain's clocks: {sunrise, noon, sunset} as whole minutes after local midnight, `day` = the
 *  minutes between the sunrise and the sunset shown (so the three always agree), the zone's abbreviation, and
 *  `exact`, the same four unrounded. */
export function sunDay(day, lat, lon, clock = OFFICIAL) {
  const { offset, abbr } = clockOf(zoneOf(lon), day, clock);
  const utc = sunTimesUTC(day, lat, lon);
  const exact = { sunrise: utc.sunrise + offset * 60, noon: utc.noon + offset * 60, sunset: utc.sunset + offset * 60 };
  exact.day = exact.sunset - exact.sunrise;
  const sunrise = Math.round(exact.sunrise), sunset = Math.round(exact.sunset);
  return { sunrise, noon: Math.round(exact.noon), sunset, day: sunset - sunrise, abbr, exact };
}

/** The end of civil twilight at a place on Spain's clocks, in whole minutes after local midnight. */
export const duskOf = (day, lat, lon, clock = OFFICIAL) =>
  Math.round(crossing(julianDay(day), lat, lon, false, CIVIL_ZENITH) + clockOf(zoneOf(lon), day, clock).offset * 60);

/** The latest sunset of `year` at a place on Spain's clocks: {day, minutes, abbr}. Every day of the year is worked out
 *  and compared on the unrounded time, so a tie on the minute goes to the real latest. It does not fall on the
 *  solstice: the equation of time moves it to late June (1 July in El Hierro). */
export function latestSunset(year, lat, lon, clock = OFFICIAL) {
  let latest = null;
  for (let m = 1; m <= 12; m++) {
    for (let d = 1, last = daysIn(year, m); d <= last; d++) {
      const day = { y: year, m, d }, s = sunDay(day, lat, lon, clock);
      if (!latest || s.exact.sunset > latest.exact) latest = { day, minutes: s.sunset, abbr: s.abbr, exact: s.exact.sunset };
    }
  }
  const { day, minutes, abbr } = latest;
  return { day, minutes, abbr };
}

// --- the lens ------------------------------------------------------------------------------------------------------

/** For each hex in `points` ([{cell, lat, lon}]) on a grid of `n` hexes: its day (sunDay) on `day` and `clock`,
 *  `values` = the `mode`'s minutes (null off the points), the hexes with the lowest and highest value (`low`, `high`:
 *  {cell, value, zone, abbr}) and the same within each zone (`zones.CE`, `zones.WE`: {low, high}). A tie on the minute goes to the exact
 *  time, so the extremes are the real first and last hexes. */
export function sunLayer(points, n, day, mode, clock = OFFICIAL) {
  const days = new Array(n).fill(null);
  const values = new Array(n).fill(null);
  const zones = {};
  for (const p of points) {
    const s = sunDay(day, p.lat, p.lon, clock);
    days[p.cell] = s;
    values[p.cell] = s[mode];
    const x = s.exact[mode], zone = zoneOf(p.lon), z = (zones[zone] ??= { low: null, high: null });
    const here = { cell: p.cell, value: s[mode], zone, abbr: s.abbr, exact: x };
    if (!z.low || x < z.low.exact) z.low = here;
    if (!z.high || x > z.high.exact) z.high = here;
  }
  const all = Object.values(zones);
  const low = all.reduce((a, z) => (!a || z.low.exact < a.exact ? z.low : a), null);
  const high = all.reduce((a, z) => (!a || z.high.exact > a.exact ? z.high : a), null);
  return { days, values, low, high, zones };
}

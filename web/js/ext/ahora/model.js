// What «España ahora» works out: the Sun's altitude at every hex at a moment and its night shading, the line where the
// Sun rises or sets, the fiestas whose declared date falls today, the next eclipse in eclipses.json, and every
// sentence of the card. No DOM, so tests/test_ahora_js.py runs it in node; every function takes the moment `now` (a
// Date), so the tests freeze time. DECISIONS E540-E543.
//
// The Sun: the NOAA equations of ../sun/solar.js (declination and equation of time) and, from the same NOAA page
// (https://gml.noaa.gov/grad/solcalc/calcdetails.html), the hour angle H = (UTC minutes + equation of time + 4 × lon)
// / 4 − 180° and the altitude asin(sin φ sin δ + cos φ cos δ cos H), without refraction. The bands are USNO's
// (https://aa.usno.navy.mil/faq/RST_defs): the Sun is up from −0.833° (the sunrise and sunset of «Sol y reloj»),
// civil twilight to −6°, nautical to −12°, astronomical to −18°, night below.
import { approx } from "../../approx.js";
import { clock as hhmm, dayMonth } from "../../format.js";
import { mapProjection, projected } from "../../geo.js";
import { lang, t } from "../../i18n.js";
import * as E from "../eclipses/model.js";
import { calendarOrder } from "../fiestas/calendar.js";
import { CIVIL_ZENITH, SUN_ZENITH, clockOf, isoDay, julianDay, parseDay, spainToday, sunAt, sunLayer, zoneOf } from "../sun/solar.js";

const RAD = Math.PI / 180;
const DAY_MS = 86400e3;
export const UP = 90 - SUN_ZENITH; // −0.833°: the Sun's upper edge on the horizon
export const CIVIL = 90 - CIVIL_ZENITH; // −6°
export const NAUTICAL = -12; // USNO
export const ASTRONOMICAL = -18; // USNO
export const NIGHT = 1 + Math.ceil(UP - ASTRONOMICAL); // the code below −18°: 19, after a code a degree from −0.833°
const EXACT_DAYS = 10; // an eclipse closer than this is counted to the day, further off rounded (approx.js)

// --- the Sun -------------------------------------------------------------------------------------------------------

/** The Julian day of a moment. */
export const julian = (now) => now.getTime() / DAY_MS + 2440587.5;

/** {decl, eot (minutes), minutes (after 0h UTC)}: what every hex shares at a moment. */
export function sunNow(now) {
  const { decl, eot } = sunAt(julian(now));
  const minutes = (now.getTime() % DAY_MS + DAY_MS) % DAY_MS / 60e3;
  return { decl, eot, minutes };
}

/** The Sun's hour angle at longitude `lon` (degrees, −180 to 180; positive in the afternoon). */
export function hourAngle(sun, lon) {
  const h = (sun.minutes + sun.eot + 4 * lon) / 4 - 180;
  return ((h % 360) + 540) % 360 - 180;
}

/** The Sun's altitude (degrees, no refraction) at a moment and place. */
export function sunAltitude(now, lat, lon) {
  const sun = sunNow(now), d = sun.decl * RAD, p = lat * RAD;
  return Math.asin(Math.sin(p) * Math.sin(d) + Math.cos(p) * Math.cos(d) * Math.cos(hourAngle(sun, lon) * RAD)) / RAD;
}

/** A hex's shading code from its altitude: 0 with the Sun up, then one a degree below −0.833° (1 to 18), NIGHT below
 *  −18°. */
export const codeOf = (alt) => (alt >= UP ? 0 : alt < ASTRONOMICAL ? NIGHT : 1 + Math.floor(UP - alt));

/** How dark each code draws: nothing by day, deeper by the degree through the three twilights, full night below
 *  −18°. A drawing convention (DECISIONS E540). */
export const ALPHA = Array.from({ length: NIGHT + 1 }, (_, c) => (c === 0 ? 0 : 0.1 + (0.52 * c) / NIGHT));
export const SHADE = (alpha) => `rgba(8, 14, 46, ${alpha.toFixed(3)})`;
export const LINE = { sunset: "#ff8a3d", sunrise: "#f6e3a1" };

/** Where each hex is on Earth for a map's projection (world.json country.projection): lonLat(cell) → [lon, lat] of its
 *  centre, and region(cell) → 1 inside any inset's box (every inset is region 1), 0 elsewhere. Inside the box every hex
 *  takes the inset's lon/lat, the sea around the islands too, so the night there is the islands' night (geo.js gives
 *  the sea of the box the main map's lon/lat); null without a projection. The region is the box test itself: with the
 *  insets open to the whole globe, a hex inside a box is exactly a hex the box's projection places (DECISIONS A304). */
export function hexGeo(projection, grid) {
  const all = mapProjection(projection && { ...projection,
    insets: (projection.insets || []).map((s) => ({ ...s, lon: [-180, 180], lat: [-90, 90] })) });
  if (!all) return null;
  const boxes = (projection.insets || []).map((s) => s.box);
  return {
    lonLat: (i) => all.inverse(grid.cx(i), grid.cy(i)),
    region(i) {
      const [x, y] = projected(projection, grid.cx(i), grid.cy(i));
      return boxes.some(([x0, y0, x1, y1]) => x >= x0 && x <= x1 && y >= y0 && y <= y1) ? 1 : 0;
    },
  };
}

const SLICE = 6500; // hexes per step of nightSteps (DECISIONS A304)

/** nightSteps(opts, slice) → a generator that builds createNight(opts) in steps, one task each for a caller that wants
 *  them (ahora/index.js runs one per idle callback): the hexes' lon/lat and region `slice` at a time (each step yields
 *  "lonlat"), then each region's table of neighbours, `slice` hexes at a time ("neighbours"); its return value is the
 *  night, after the last neighbours. */
export function* nightSteps({ grid, owner, lonLat, region }, slice = SLICE) {
  const n = grid.size;
  const lon = new Float64Array(n), sinLat = new Float64Array(n), cosLat = new Float64Array(n), reg = new Uint8Array(n);
  const landPoints = [];
  for (let i = 0; i < n; i++) {
    const ll = lonLat(i), [x, y] = ll;
    lon[i] = x;
    sinLat[i] = Math.sin(y * RAD);
    cosLat[i] = Math.cos(y * RAD);
    reg[i] = region(i, ll);
    if (owner[i] >= 0) landPoints.push({ cell: i, lon: x, lat: y });
    if ((i + 1) % slice === 0 || i + 1 === n) yield "lonlat";
  }
  // Each region's hexes in ascending order and, for each, its six neighbours' indices in the region (−1: off the grid
  // or in another region), so a minute's line reads typed arrays instead of a Map (lines()).
  const local = new Int32Array(n);
  const regions = [...new Set(reg)].sort((a, b) => a - b).map((r) => {
    let m = 0;
    for (let i = 0; i < n; i++) if (reg[i] === r) local[i] = m++;
    const cells = new Int32Array(m);
    for (let i = 0; i < n; i++) if (reg[i] === r) cells[local[i]] = i;
    return { region: r, cells, nb: new Int32Array(m * 6) };
  });
  let done = 0;
  for (const { region: r, cells, nb } of regions) {
    for (let k = 0; k < cells.length; k++) {
      for (let d = 0; d < 6; d++) {
        const j = grid.neighbour(cells[k], d);
        nb[6 * k + d] = j >= 0 && reg[j] === r ? local[j] : -1;
      }
      if (++done % slice === 0 && done < n) yield "neighbours";
    }
  }
  return night({ grid, owner, n, lon, sinLat, cosLat, reg, landPoints, regions });
}

/**
 * createNight({grid, owner, lonLat, region}) → the night on a grid of hexes, all at once (nightSteps in steps):
 *   lonLat(cell) → [lon, lat] of the hex's centre; region(cell, its lonLat) → 0 for the main map, 1 inside an inset
 *   (hexGeo; a line never joins two regions: the Canaries are drawn beside the peninsula, not where they are)
 *   codes(now, out?)          → Uint8Array of every hex's code (codeOf)
 *   upFlips()                 → how many hexes the last codes() turned from Sun up to down or back (every hex the
 *                               first time): with none, the lines of the minute before still hold (kinds())
 *   lines(codes, now)         → [{region, kind: "sunset" | "sunrise", edges ([x0, y0, x1, y1] in world km), day (the
 *                               day-side hexes on it)}], the hex edges between hexes with the Sun up and down; the same
 *                               edges, in the same order, as eclipses/model.js bandEdges
 *   kinds(lines, now)         → those lines with each kind worked out again for `now`
 *   sun(codes, now, lines, {lazy}) → the card's Sun line: {kind: "sunset" | "sunrise", cell} where a line crosses
 *                               land with the Sun up; {kind: "night" | "day", at} when every land hex has the Sun down
 *                               or up, `at` the next first sunrise (night) or sunset (day) in Spain; {kind: "splitNight"
 *                               | "splitDay", at} when the main map is all night (all day) and the insets are not, `at`
 *                               the insets' next first sunset (sunrise). Each `at` is {cell, minutes, zone, abbr, at
 *                               (UTC ms), day}, still to come. With `lazy`, {kind: "wait"} while a day's sunLayer it
 *                               needs is not worked out yet (extremes() and a call without `lazy` work them out)
 *   extremes(day)             → that day's first and last sunrise and sunset in Spain (in UTC): {sunrise: {first,
 *                               last}, sunset: {first, last}}, each {cell, minutes, zone, abbr}
 */
export function createNight(opts) {
  const steps = nightSteps(opts);
  for (;;) {
    const r = steps.next();
    if (r.done) return r.value;
  }
}

function night({ grid, owner, n, lon, sinLat, cosLat, reg, landPoints, regions }) {
  const layers = new Map(); // "2026-12-03|sunrise" → sunLayer
  const layerKey = (day, mode) => `${isoDay(day)}|${mode}`;
  const wasUp = new Uint8Array(n); // the last codes()' Sun up (1) or down (0) at each hex
  let flips = n, counted = false;

  function codes(now, out = new Uint8Array(n)) {
    const sun = sunNow(now), sd = Math.sin(sun.decl * RAD), cd = Math.cos(sun.decl * RAD);
    const h0 = (sun.minutes + sun.eot) / 4 - 180;
    let changed = 0;
    for (let i = 0; i < n; i++) {
      const s = sinLat[i] * sd + cosLat[i] * cd * Math.cos((h0 + lon[i]) * RAD);
      const code = codeOf(Math.asin(Math.max(-1, Math.min(1, s))) / RAD), up = code === 0 ? 1 : 0;
      if (up !== wasUp[i]) { wasUp[i] = up; changed++; }
      out[i] = code;
    }
    flips = counted ? changed : n; // the first call counts every hex
    counted = true;
    return out;
  }

  const kindAt = (sun, cell) => (hourAngle(sun, lon[cell]) > 0 ? "sunset" : "sunrise");

  function lines(c, now) {
    const sun = sunNow(now), out = [], { corners } = grid;
    for (const { region: r, cells, nb } of regions) {
      const edges = [], day = [];
      for (let k = 0; k < cells.length; k++) {
        const cell = cells[k];
        if (c[cell] !== 0) continue;
        let on = false;
        for (let d = 0; d < 6; d++) {
          const j = nb[6 * k + d];
          if (j < 0 || c[cells[j]] === 0) continue;
          const [ax, ay] = corners[d], [bx, by] = corners[(d + 1) % 6];
          const x = grid.cx(cell), y = grid.cy(cell);
          edges.push([x + ax, y + ay, x + bx, y + by]);
          on = true;
        }
        if (on) day.push(cell);
      }
      if (edges.length) out.push({ region: r, kind: kindAt(sun, day[0]), edges, day });
    }
    return out;
  }

  const kinds = (ls, now) => {
    const sun = sunNow(now);
    return ls.map((l) => ({ ...l, kind: kindAt(sun, l.day[0]) }));
  };

  // The layer of a day and mode, worked out once.
  const layer = (day, mode) => {
    const key = layerKey(day, mode);
    if (!layers.has(key)) layers.set(key, sunLayer(landPoints, n, day, mode));
    return layers.get(key);
  };
  // A zone's extreme as a moment: its local minutes on that day's clock, back to UTC.
  const utcOf = (x, day) => Date.UTC(day.y, day.m - 1, day.d) + (x.exact - clockOf(x.zone, day).offset * 60) * 60e3;
  const pick = (day, mode, which) => {
    const key = (x) => utcOf(x, day) * (which === "low" ? 1 : -1);
    const best = Object.values(layer(day, mode).zones).map((z) => z[which]).reduce((a, x) => (key(x) < key(a) ? x : a));
    return { cell: best.cell, minutes: best.value, zone: best.zone, abbr: best.abbr, at: utcOf(best, day), day };
  };
  // The first sunrise or sunset of a day in the insets (region 1), compared in UTC.
  const pickInset = (day, mode) => {
    const L = layer(day, mode);
    let best = null;
    for (const p of landPoints) {
      if (reg[p.cell] === 0) continue;
      const s = L.days[p.cell], x = { cell: p.cell, value: s[mode], zone: zoneOf(p.lon), abbr: s.abbr, exact: s.exact[mode] };
      const at = utcOf(x, day);
      if (!best || at < best.at) best = { cell: x.cell, minutes: x.value, zone: x.zone, abbr: x.abbr, at, day };
    }
    return best;
  };
  const extremes = (day) => ({
    sunrise: { first: pick(day, "sunrise", "low"), last: pick(day, "sunrise", "high") },
    sunset: { first: pick(day, "sunset", "low"), last: pick(day, "sunset", "high") },
  });

  // The hex where the line runs: the middle of its day-side land hexes from north to south; with none on land (the
  // line over the sea), the land hex with the Sun up nearest the middle of the line.
  function place(line, c) {
    const byRow = (a, b) => grid.cy(a) - grid.cy(b) || grid.cx(a) - grid.cx(b);
    const land = line.day.filter((i) => owner[i] >= 0).sort(byRow);
    if (land.length) return land[(land.length - 1) >> 1];
    const mid = [...line.day].sort(byRow)[(line.day.length - 1) >> 1];
    let best = null, bestD = Infinity;
    for (const p of landPoints) {
      if (c[p.cell] !== 0 || reg[p.cell] !== line.region) continue;
      const d = Math.hypot(grid.cx(p.cell) - grid.cx(mid), grid.cy(p.cell) - grid.cy(mid));
      if (d < bestD) { best = p.cell; bestD = d; }
    }
    return best;
  }

  function sun(c, now, ls = lines(c, now), { lazy = false } = {}) {
    let up = 0, upMain = 0;
    for (const p of landPoints) {
      if (c[p.cell] !== 0) continue;
      up++;
      if (reg[p.cell] === 0) upMain++;
    }
    if (up > 0 && up < landPoints.length) {
      const on = ls.map((l) => ({ l, cell: place(l, c) })).filter((x) => x.cell != null);
      const main = on.find((x) => x.l.day.some((i) => owner[i] >= 0)) ?? on[0]; // a line over land first
      if (main) return { kind: main.l.kind, cell: main.cell };
    }
    // No line crosses land with the Sun up, so the land of each region is all day or all night: the next first sunrise
    // or sunset still to come, of all Spain or of the insets, today or tomorrow.
    const [kind, mode, inset] = up === 0 ? ["night", "sunrise", false] : up === landPoints.length ? ["day", "sunset", false]
      : upMain === 0 ? ["splitNight", "sunset", true] : ["splitDay", "sunrise", true];
    for (let day = spainToday(now), k = 0; k < 2; k++, day = nextDay(day)) {
      if (lazy && !layers.has(layerKey(day, mode))) return { kind: "wait" };
      const at = inset ? pickInset(day, mode) : pick(day, mode, "low");
      if (at.at > now.getTime()) return { kind, at };
    }
    return { kind: "wait" }; // not reached: a sunrise and a sunset every day in Spain
  }

  return { n, landPoints, codes, upFlips: () => flips, lines, kinds, sun, extremes, region: (i) => reg[i] };
}

const nextDay = ({ y, m, d }) => {
  const x = new Date(Date.UTC(y, m - 1, d + 1));
  return { y: x.getUTCFullYear(), m: x.getUTCMonth() + 1, d: x.getUTCDate() };
};

// --- the clocks ----------------------------------------------------------------------------------------------------

/** Hours east of UTC of an official zone ("CE", "WE") at a moment: summer time starts and ends at 01:00 UTC, so before
 *  that hour a day keeps the day before's offset. */
export function offsetAt(zone, now) {
  const before = now.getUTCHours() < 1, x = new Date(now.getTime() - (before ? DAY_MS : 0));
  return clockOf(zone, { y: x.getUTCFullYear(), m: x.getUTCMonth() + 1, d: x.getUTCDate() }).offset;
}

/** "18:42": the time on an official zone's clock at a moment. */
export const clockAt = (zone, now) => hhmm(Math.floor(((now.getTime() % DAY_MS) + DAY_MS) % DAY_MS / 60e3) + offsetAt(zone, now) * 60);

// --- the fiestas ---------------------------------------------------------------------------------------------------

const holds = (f, iso) => (f.days || []).some(([a, b]) => a <= iso && iso <= b);

/** The fiestas whose declared date falls on `iso`, in the calendar's order. */
export const todayFiestas = (fiestas, iso, locale) => fiestas.filter((f) => holds(f, iso)).sort(calendarOrder(locale));

/** The next fiesta to start after `iso` ({fiesta, start, days}: days from `iso`), the calendar's order breaking a tie;
 *  null when the data's days end first. */
export function nextFiesta(fiestas, iso, locale) {
  let start = null, list = [];
  for (const f of fiestas) {
    for (const [a] of f.days || []) {
      if (a <= iso || (start && a > start)) continue;
      if (a !== start) { start = a; list = []; }
      if (!list.includes(f)) list.push(f);
    }
  }
  if (!start) return null;
  const days = Math.round((Date.parse(start) - Date.parse(iso)) / DAY_MS);
  return { fiesta: list.sort(calendarOrder(locale))[0], start, days };
}

/** The fiestas of `iso`'s month (by the months their text names) with no declared day in that month this year. */
export function monthUndated(fiestas, iso) {
  const [y, m] = iso.split("-").map(Number), from = iso.slice(0, 8) + "01";
  const to = isoDay({ y, m, d: new Date(Date.UTC(y, m, 0)).getUTCDate() });
  return fiestas.filter((f) => f.months.includes(m) && !(f.days || []).some(([a, b]) => a <= to && b >= from)).length;
}

/** "{name} ({place})": the map's name of its municipality when it has one (`municipality(code)`), else the source's
 *  place text, else the community (a State fiesta named after its town). */
export const fiestaLabel = (f, municipality = () => null) =>
  `${f.name} (${(f.municipalities?.length === 1 && municipality(f.municipalities[0])) || f.place || f.community})`;

// --- the eclipse ---------------------------------------------------------------------------------------------------

/** The eclipse line at a moment, from eclipses.json's list: {kind: "future", eclipse, days} | {kind: "today", eclipse,
 *  start ("19:31" on the peninsula's clock)} | {kind: "now", eclipse, moment ("19:47:12", for the link's
 *  eclipse_hora)} | {kind: "none"} after the last one in the file. */
export function eclipseLine(eclipses, now) {
  const today = spainToday(now);
  const next = eclipses.find((e) => E.countdown(today, e.date).when !== "past");
  if (!next) return { kind: "none" };
  const c = E.countdown(today, next.date);
  if (c.when === "future") return { kind: "future", eclipse: next, days: c.days };
  const s = Math.floor((now.getTime() - Date.parse(`${next.date}T00:00:00Z`)) / 1000), off = E.peninsulaOffset(next.date);
  if (s < next.spain.first_c1) return { kind: "today", eclipse: next, start: hhmm(E.minuteOf(next.spain.first_c1, off)) };
  if (s <= next.spain.last_c4) return { kind: "now", eclipse: next, moment: E.formatMoment(s, off) };
  const after = eclipses.find((e) => E.countdown(today, e.date).when === "future");
  return after ? { kind: "future", eclipse: after, days: E.countdown(today, after.date).days } : { kind: "none" };
}

// --- the card ------------------------------------------------------------------------------------------------------

// A count of fiestas as the web's game texts say it (A129): one rounded figure, in words when it has them.
const count = (n, L) => (n > 0 ? approx(n, L, { feminine: true }) : "0");
// Days to go: exact under EXACT_DAYS, rounded beyond.
const days = (n, L) => (n < EXACT_DAYS ? String(n) : approx(n, L));

const where = (x, placeOf) => placeOf(x.cell);
const timeIn = (x) => `${hhmm(x.minutes)}${x.zone === "WE" ? t("ahora.zone.WE") : ""}`;

/**
 * Every sentence of the card at `now`, from `state`: {sun (createNight().sun), extremes (createNight().extremes),
 * placeOf(cell), municipality(INE code) → the map's name, fiestas (fiestas.json, or null while loading, false when it
 * failed), eclipses (eclipses.json, or null / false), locale, exact (the eclipse lens is open beside the card: its days
 * to go exact, as the lens says them)}. → {clock, sun, fiestas: {lead, items: [{fiesta, label, when}], more, next,
 * month: {text, n}}, eclipse: {text, kind, id?, moment?}, fold: [sentences]}.
 */
export function cardSentences(state, now) {
  const { placeOf, locale } = state;
  const today = spainToday(now), iso = isoDay(today), L = lang();
  const out = { clock: t("ahora.clock", { ce: clockAt("CE", now), we: clockAt("WE", now) }) };

  const s = state.sun;
  if (!s || s.kind === "wait") out.sun = t("ahora.sun.wait");
  else if (s.kind === "sunset" || s.kind === "sunrise") out.sun = t(`ahora.sun.${s.kind}`, { place: placeOf(s.cell) });
  else out.sun = t(`ahora.sun.${s.kind}`, { place: where(s.at, placeOf), time: timeIn(s.at) });

  out.fiestas = fiestaLines(state.fiestas, iso, locale, L, state.municipality);
  out.eclipse = eclipseSentence(state.eclipses, now, L, state.exact);

  const fold = [];
  if (state.extremes) {
    const { sunrise, sunset } = state.extremes, at = (x) => ({ place: where(x, placeOf), time: `${hhmm(x.minutes)} ${x.abbr}` });
    fold.push(t("ahora.fold.sunrise", { a: at(sunrise.first).place, at: at(sunrise.first).time, b: at(sunrise.last).place, bt: at(sunrise.last).time }));
    fold.push(t("ahora.fold.sunset", { a: at(sunset.first).place, at: at(sunset.first).time, b: at(sunset.last).place, bt: at(sunset.last).time }));
  }
  if (out.eclipse.kind === "future") fold.push(t("ahora.fold.eclipseDays", { n: out.eclipse.days }));
  if (state.fiestas) {
    const fs = state.fiestas.fiestas;
    fold.push(t("ahora.fold.fiestaRule", { years: state.fiestas.days_years.join(", ") }), t("ahora.fold.fiestaDay"));
    if (state.fiestas.days_years.includes(today.y)) { // outside them the month's count is every fiesta of the month
      fold.push(t("ahora.fold.fiestaCounts", { n: out.fiestas.month?.n ?? 0, none: fs.filter((f) => !f.when).length }));
    }
    fold.push(t("ahora.fold.fiestaSources", { vintage: state.fiestas.vintage }));
  }
  fold.push(t("ahora.fold.clock"), t("ahora.fold.sun"));
  if (state.eclipses) fold.push(t("ecl.credit", { credit: state.eclipses.acknowledgement }));
  fold.push(t("ahora.fold.shade"), t("ahora.fold.place"));
  out.fold = fold;
  return out;
}

const monthAll = (n, L) => (n ? t("ahora.fiestas.monthAll", { n, count: count(n, L) }) : t("ahora.fiestas.monthNone"));

function fiestaLines(doc, iso, locale, L, municipality) {
  if (doc === false) return { lead: t("ahora.fiestas.error"), items: [] };
  if (!doc) return { lead: t("ahora.fiestas.wait"), items: [] };
  const year = +iso.slice(0, 4), month = +iso.slice(5, 7), fs = doc.fiestas;
  const inMonth = fs.filter((f) => f.months.includes(month)).length;
  if (!doc.days_years?.includes(year)) {
    return { lead: t("ahora.fiestas.outside", { year: doc.days_years?.at(-1) ?? year }), items: [],
      month: { text: monthAll(inMonth, L), n: inMonth } };
  }
  const today = todayFiestas(fs, iso, locale);
  const undated = monthUndated(fs, iso);
  const monthLine = { n: undated, text: undated ? t("ahora.fiestas.month", { n: undated, count: count(undated, L) })
    : monthAll(inMonth, L) };
  const item = (f) => ({ fiesta: f, label: fiestaLabel(f, municipality), when: f.when });
  if (today.length) {
    const shown = today.slice(0, 3);
    return {
      lead: t("ahora.fiestas.today"),
      items: shown.map(item),
      more: today.length > shown.length ? t("ahora.fiestas.more", { n: today.length - shown.length, count: count(today.length - shown.length, L) }) : "",
      rest: today.slice(3).map(item),
      month: monthLine,
    };
  }
  const next = nextFiesta(fs, iso, locale);
  const lead = next
    ? `${t("ahora.fiestas.none")} ${t(next.days === 1 ? "ahora.fiestas.nextTomorrow" : "ahora.fiestas.next", {
      name: next.fiesta.name, n: next.days, count: days(next.days, L) })}`
    : t("ahora.fiestas.none");
  return { lead, items: [], month: monthLine };
}

function eclipseSentence(doc, now, L, exact = false) {
  if (doc === false) return { kind: "error", text: t("ahora.ecl.error") };
  if (!doc) return { kind: "wait", text: t("ahora.ecl.wait") };
  const line = eclipseLine(doc.eclipses, now);
  if (line.kind === "none") return { kind: "none", text: t("ahora.ecl.none") };
  const e = line.eclipse, d = parseDay(e.date);
  const kinds = { kind: t(`ahora.ecl.kind.${e.kind}`) }; // with its article in English
  const what = t("ahora.ecl.which", { ...kinds, day: dayMonth(d.m, d.d), year: d.y });
  if (line.kind === "now") return { kind: "now", id: e.id, moment: line.moment, text: t("ahora.ecl.now") };
  if (line.kind === "today") return { kind: "today", id: e.id, text: `${t("ahora.ecl.today", kinds)} ${t("ahora.ecl.starts", { time: line.start })}` };
  const n = line.days;
  const when = n === 1 ? t("ahora.ecl.tomorrow") : t("ahora.ecl.left", { n, count: exact ? String(n) : days(n, L) });
  return { kind: "future", id: e.id, days: n, text: `${what} ${when}` };
}

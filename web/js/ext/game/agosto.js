// «Andar en agosto», a section of the Camino tab, without the DOM: a stage walked on a normal August day with a bottle
// of water, town by town (DECISIONS A224, A225, E524-E527). agostoPanel.js draws it; tests/test_peregrino_js.py runs it
// in node.
//
// The stage is peregrino.json's (pipeline/build/spain_peregrino.py): its towns on the federation's km, the fountains
// mapped in OpenStreetMap within 250 m of its line, and the August mean maximum and minimum (1991-2020) of each hex it
// crosses. The air temperature at an hour is Parton and Logan's diurnal curve through those two figures, between the
// 15 August sunrise and sunset at the stage's midpoint (solar.js). Pace, bottle, departure hours and drinking rates are
// the game's conventions (E524); only the top rate rests on a source (NIOSH). Every sentence keeps one rounded figure
// (approx.js); the exact figures are in the section's fold (A128, A129, A225).
import { country } from "../../app/country.js";
import { approx } from "../../approx.js";
import { lang, t } from "../../i18n.js";
import { FIRST_YEAR, LAST_YEAR, sunDay } from "../sun/solar.js";

/** Walking pace, km/h, flat and without stops (a convention). */
export const PACE_KMH = 4;
/** The bottle, litres, full at the start and at every fountain passed (a convention). */
export const BOTTLE_L = 1.5;
/** Litres drunk per hour by the air temperature at that moment: under `below` °C, `rate`. The 0.75 L/h of the hottest
 *  band sits in NIOSH's 0.71-0.95 L/h «en ambientes calurosos» (DHHS (NIOSH) publication 2017-126); the cuts at 20 and
 *  25 °C and the two lower rates are the game's (E524). */
export const BANDS = [{ below: 20, rate: 0.25 }, { below: 25, rate: 0.5 }, { below: Infinity, rate: 0.75 }];
/** Departure hours, whole hours on the official clock. */
export const HOURS = [5, 6, 7, 8, 9, 10, 11, 12];
/** Parton and Logan (1981) for air at 150 cm: a (h), b, c (h). */
export const PL = { a: 1.86, b: 2.2, c: -0.17 };
/** The day whose sunrise and sunset shape the curve: 15 August (month 1-based, as solar.js). */
export const DAY = { m: 8, d: 15 };
const STEP_KM = 0.1; // the walk drinks at the temperature of the start of each step this long (or shorter, to a stop)
const KEPT = 100; // stages remembered in the stored record (33 on the Camino)
const EPS = 1e-9;

/** The air temperature at clock hour `h` (any real number; taken modulo 24) of a day whose mean minimum and maximum are
 *  tmin and tmax, with sunrise and sunset at `rise` and `set` (hours). Parton, W.J. and Logan, J.A. (1981), "A model
 *  for diurnal variation in soil and air temperature", Agricultural Meteorology 23: 205-216: by day a sine from tmin at
 *  rise + c, peaking at tmax (Y + 2a) / 2 hours later; after sunset an exponential decay towards tmin. The same day
 *  repeats, so the small hours fall from the evening before. */
export function airTemp(h, tmin, tmax, rise, set) {
  const { a, b, c } = PL, Y = set - rise, Z = 24 - Y;
  const day = (x) => tmin + (tmax - tmin) * Math.sin((Math.PI * (x - rise - c)) / (Y + 2 * a));
  const x = h - 24 * Math.floor(h / 24);
  if (x >= rise + c && x <= set) return day(x);
  const n = (x - set + 24) % 24; // hours since sunset
  return tmin + (day(set) - tmin) * Math.exp((-b * n) / Z);
}

/** Litres per hour at air temperature T (BANDS). */
export const rate = (T) => BANDS.find((band) => T < band.below).rate;

/** The heat stretch of a stage at `km`: {km, cell, tmin, tmax, from}. */
export function heatAt(stage, km) {
  let run = stage.heat[0];
  for (const h of stage.heat) if (h.km <= km + EPS) run = h;
  return run;
}

/** The sunrise and sunset (hours on the official clock, unrounded) of DAY in `year` at the stage's midpoint, and the
 *  clock's abbreviation. A year solar.js does not cover takes the nearest it does. */
export function sunFor(stage, year) {
  const y = Math.min(LAST_YEAR, Math.max(FIRST_YEAR, year));
  const s = sunDay({ y, ...DAY }, stage.at[1], stage.at[0]);
  return { rise: s.exact.sunrise / 60, set: s.exact.sunset / 60, abbr: s.abbr, year: y };
}

/** The air temperature on the stage at `km` and clock hour `h`. */
export const tempAt = (stage, km, h, sun) => {
  const run = heatAt(stage, km);
  return airTemp(h, run.tmin, run.tmax, sun.rise, sun.set);
};

/** The point at `km` of a stage's `track` (peregrino.json: a point every `step` km of the stage's `total` km, the last
 *  one its end, so the last step is shorter). */
export function trackPoint(track, step, total, km) {
  const k = Math.max(0, Math.min(track.length - 2, Math.floor(km / step + EPS)));
  const a = step * k, b = Math.min(total, step * (k + 1)), f = b > a ? Math.max(0, Math.min(1, (km - a) / (b - a))) : 0;
  const [x0, y0] = track[k], [x1, y1] = track[k + 1];
  return [x0 + (x1 - x0) * f, y0 + (y1 - y0) * f];
}

/** The km of the next mapped fountain strictly ahead of `km`, or null. */
export const nextFountain = (stage, km) => stage.fountains.find((f) => f.km > km + EPS)?.km ?? null;

/**
 * The stage walked from km 0 at `hour` (official clock), on the day `sun` ({rise, set}), without stopping: the departure
 * hour is the only choice (E524). The bottle starts full, drains at rate(T) per hour walked, T the air temperature at
 * the start of each step, and fills to the top at every fountain passed (one at a town fills before the town is
 * reached). Returns {outcome: "arrived" | "dry", reached (the last town passed, or the stage's start), km (where the
 * walk ended), hour, water, events: [{kind: "start" | "fountain" | "town" | "dry" | "end", km, hour, water, temp, name?,
 * next? (km of the next fountain ahead), index? (of the town)}]}. `bottle` (litres) is BOTTLE_L but for the tests.
 */
export function walk(stage, hour, sun, bottle = BOTTLE_L) {
  const stops = [...stage.fountains.map((f) => ({ km: f.km, kind: "fountain" })),
    ...stage.towns.map((x, index) => ({ km: x.km, kind: "town", name: x.name, index }))]
    .sort((p, q) => p.km - q.km || (p.kind === "fountain" ? -1 : 1));
  let km = 0, h = hour, water = bottle, reached = stage.from, k = 0;
  const events = [];
  const event = (kind, extra = {}) => {
    const e = { kind, km: round(km, 2), hour: h, water: round(water, 3), temp: round(tempAt(stage, km, h, sun), 1), ...extra };
    events.push(e);
    return e;
  };
  const end = (outcome) => ({ outcome, reached, km: round(km, 2), hour: h, water: round(water, 3), events });
  for (; k < stops.length && stops[k].km <= EPS; k++) if (stops[k].kind === "fountain") water = bottle;
  event("start", { next: nextFountain(stage, 0) });
  while (km < stage.km - EPS) {
    const target = Math.min(stage.km, (Math.floor(km / STEP_KM + EPS) + 1) * STEP_KM, k < stops.length ? stops[k].km : Infinity);
    const step = target - km, litresPerKm = rate(tempAt(stage, km, h, sun)) / PACE_KMH;
    if (water < litresPerKm * step - EPS) { // runs dry inside this step
      const left = water / litresPerKm;
      km += left;
      h += left / PACE_KMH;
      water = 0;
      event("dry");
      return end("dry");
    }
    water = Math.max(0, water - litresPerKm * step);
    km = target;
    h += step / PACE_KMH;
    for (; k < stops.length && stops[k].km <= km + EPS; k++) {
      const stop = stops[k];
      if (stop.kind === "fountain") {
        water = bottle;
        event("fountain");
        continue;
      }
      reached = stop.name;
      const last = stop.index === stage.towns.length - 1;
      event(last ? "end" : "town", { name: stop.name, index: stop.index, next: nextFountain(stage, km) });
      if (last) return end("arrived");
    }
  }
  return end("arrived"); // a stage whose last town sits short of its km (not in peregrino.json)
}

const round = (x, d) => Math.round(x * 10 ** d) / 10 ** d;

/** The latest departure hour (HOURS) that arrives, or null when none does. */
export function latestHour(stage, sun, bottle = BOTTLE_L) {
  let best = null;
  for (const hour of HOURS) if (walk(stage, hour, sun, bottle).outcome === "arrived") best = hour;
  return best;
}

/** Whether some departure hour of HOURS runs dry on the stage: a stage that can be lost. */
export const losable = (stage, sun) => latestHour(stage, sun) !== HOURS.at(-1);

/** The stored record, cleaned: {[stage id]: the latest departure hour that arrived (HOURS)}. With `ids`, only those
 *  stages. Anything else (null, a string, a tampered entry) is dropped. */
export function normalize(saved, ids = null) {
  const s = saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {};
  const out = {};
  for (const [id, best] of Object.entries(s).slice(0, KEPT)) {
    if ((!ids || ids.includes(id)) && HOURS.includes(best)) out[id] = best;
  }
  return out;
}

/** The record after a walk of stage `id` from `hour` that ended in `outcome`: an arrival later than the stored one
 *  replaces it. */
export function record(saved, id, hour, outcome) {
  const s = normalize(saved);
  if (outcome !== "arrived" || !HOURS.includes(hour) || (s[id] != null && s[id] >= hour)) return s;
  return { ...s, [id]: hour };
}

/** An hour of the clock (rounded to the nearest whole hour) as the sentences say it: «las siete de la mañana». */
export const hourText = (h) => t(`game.agosto.hour.${((Math.round(h) % 24) + 24) % 24}`);

/** What the bottle holds, to the nearest quarter of a litre: «medio litro», «casi nada». */
export function waterText(litres) {
  const q = Math.round(litres * 4);
  return t(`game.agosto.water.q${Math.min(q, Math.round(BOTTLE_L * 4))}`);
}

const fig = (x) => approx(x, lang());

/** A town's sentences (event from walk()): {hour, heat, water, fountain}. */
export function townSentences(stage, e) {
  const ahead = e.next == null ? null : e.next - e.km;
  return {
    hour: t("game.agosto.at", { town: e.name ?? stage.from, hour: hourText(e.hour) }),
    heat: t("game.agosto.heat", { fig: fig(Math.max(1, e.temp)) }),
    water: t(e.water >= BOTTLE_L - EPS ? "game.agosto.full" : "game.agosto.left", { water: waterText(e.water) }),
    fountain: ahead == null ? t("game.agosto.noFountain", { to: stage.to }) : t("game.agosto.fountain", { fig: fig(Math.max(0.1, ahead)) }),
  };
}

/** The sentences of a finished walk: {verdict (a dry one says how far you got and the last town passed), best and
 *  latest (once the stage has been arrived at; latest says when every offered hour arrives instead of naming a limit
 *  the data do not set)}. */
export function sentences(stage, result, best, latest) {
  const dryAt = { fig: fig(Math.max(0.1, result.km)), town: result.reached };
  const verdict = result.outcome === "arrived" ? t("game.agosto.arrived", { to: stage.to })
    : t(result.reached === stage.from ? "game.agosto.dryStart" : "game.agosto.dry", dryAt);
  const latestKey = latest == null ? "game.agosto.none" : latest === HOURS.at(-1) ? "game.agosto.always" : "game.agosto.latest";
  return {
    verdict,
    best: best == null ? null : t("game.agosto.best", { hour: hourText(best) }),
    latest: best == null ? null : t(latestKey, { hour: latest == null ? "" : hourText(latest) }),
  };
}

/** A figure as the fold and the meters write it: exact, with `digits` decimals in the page's locale. */
export const exact = (x, digits = 2) =>
  x.toLocaleString(country().locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** An hour (unrounded) on the clock: «7:23». */
export function clock(h) {
  const m = Math.round(h * 60);
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
}

/** peregrino.json's fountain buffer in metres, as the texts say it. */
export const bufferMetres = (doc) => Math.round(doc.buffer_km * 1000);

/** The fold's lines for a stage of `doc` (peregrino.json) on the day `sun`: the exact figures and their sources. */
export function foldLines(doc, stage, sun) {
  const list = (xs) => xs.join("; "), m = bufferMetres(doc), period = doc.rocio_vintage;
  const heat = stage.heat.map((h) => {
    const run = t("game.agosto.fold.heatRun", { km: exact(h.km, 1), tmin: exact(h.tmin, 1), tmax: exact(h.tmax, 1) });
    return h.from === "province" ? t("game.agosto.fold.province", { run }) : run;
  });
  return [
    t("game.agosto.fold.towns", { from: stage.from, list: list(stage.towns.map((x) => `${x.name} ${exact(x.km)}`)) }),
    stage.scaled ? t("game.agosto.fold.scaled", { chain: exact(stage.chain_km), km: exact(stage.km) }) : null,
    stage.fountains.length ? t("game.agosto.fold.fountains", { m, list: list(stage.fountains.map((f) => exact(f.km))) })
      : t("game.agosto.fold.noFountains", { m }),
    t("game.agosto.fold.positions"),
    t("game.agosto.fold.names"),
    t("game.agosto.fold.osm", { vintage: doc.osm_vintage }),
    t("game.agosto.fold.heat", { period, list: list(heat) }),
    t("game.agosto.fold.heatSource", { period }),
    t("game.agosto.fold.sun", { year: sun.year, rise: clock(sun.rise), set: clock(sun.set), abbr: sun.abbr }),
    t("game.agosto.fold.formula"),
    t("game.agosto.fold.rules"),
    t("game.agosto.fold.niosh"),
    t("game.agosto.fold.medical"),
  ].filter(Boolean);
}

/** The share line: where the walk set off, at what hour, how it ended, and the game's link. */
export function shareText(stage, hour, result, url) {
  const key = result.outcome === "arrived" ? "game.agosto.share.arrived" : "game.agosto.share.dry";
  return [t(key, { from: stage.from, to: stage.to, town: result.reached, hour: hourText(hour) }), url].filter(Boolean).join("\n");
}

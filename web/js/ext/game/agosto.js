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

/** The km of the next mapped fountain strictly ahead of `km`, or null. */
export const nextFountain = (stage, km) => stage.fountains.find((f) => f.km > km + EPS)?.km ?? null;

/**
 * The stage walked from km 0 at `hour` (official clock), on the day `sun` ({rise, set}). The bottle starts full, drains
 * at rate(T) per hour walked, T the air temperature at the start of each step, and fills to the top at every fountain
 * passed (one at a town fills before the town is reached). At each town but the last, `decide(event, index)` says
 * "seguir" (the default), "parar" (the walk ends there) or "esperar" (the walk pauses there for the player's choice).
 * Returns {outcome: "arrived" | "stopped" | "dry" | "waiting", reached (the last town reached, or the stage's start),
 * km (where the walk ended), hour, water, events: [{kind: "start" | "fountain" | "town" | "dry" | "end", km, hour, water,
 * temp, name?, next? (km of the next fountain ahead), index? (of the town)}]}.
 */
export function walk(stage, hour, sun, decide = () => "seguir") {
  const stops = [...stage.fountains.map((f) => ({ km: f.km, kind: "fountain" })),
    ...stage.towns.map((x, index) => ({ km: x.km, kind: "town", name: x.name, index }))]
    .sort((p, q) => p.km - q.km || (p.kind === "fountain" ? -1 : 1));
  let km = 0, h = hour, water = BOTTLE_L, reached = stage.from, k = 0;
  const events = [];
  const event = (kind, extra = {}) => {
    const e = { kind, km: round(km, 2), hour: h, water: round(water, 3), temp: round(tempAt(stage, km, h, sun), 1), ...extra };
    events.push(e);
    return e;
  };
  const end = (outcome) => ({ outcome, reached, km: round(km, 2), hour: h, water: round(water, 3), events });
  for (; k < stops.length && stops[k].km <= EPS; k++) if (stops[k].kind === "fountain") water = BOTTLE_L;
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
        water = BOTTLE_L;
        event("fountain");
        continue;
      }
      reached = stop.name;
      const last = stop.index === stage.towns.length - 1;
      const e = event(last ? "end" : "town", { name: stop.name, index: stop.index, next: nextFountain(stage, km) });
      if (last) return end("arrived");
      const choice = decide(e, stop.index);
      if (choice === "parar") return end("stopped");
      if (choice === "esperar") return end("waiting");
    }
  }
  return end("arrived"); // a stage whose last town sits short of its km (not in peregrino.json)
}

const round = (x, d) => Math.round(x * 10 ** d) / 10 ** d;

/** The latest departure hour (HOURS) that arrives walking on at every town, or null when none does. */
export function latestHour(stage, sun) {
  let best = null;
  for (const hour of HOURS) if (walk(stage, hour, sun).outcome === "arrived") best = hour;
  return best;
}

const isTries = (n) => Number.isInteger(n) && n >= 0;

/** The stored record, cleaned: {[stage id]: {best: the latest departure hour that arrived (HOURS) | null, tries}}.
 *  With `ids`, only those stages. Anything else (null, a string, a tampered entry) is dropped. */
export function normalize(saved, ids = null) {
  const s = saved && typeof saved === "object" && !Array.isArray(saved) ? saved : {};
  const out = {};
  for (const [id, v] of Object.entries(s).slice(0, KEPT)) {
    if (ids && !ids.includes(id)) continue;
    if (!v || typeof v !== "object" || !isTries(v.tries)) continue;
    out[id] = { best: HOURS.includes(v.best) ? v.best : null, tries: v.tries };
  }
  return out;
}

/** The record after a walk of stage `id` from `hour` that ended in `outcome` ("waiting" counts nothing). */
export function record(saved, id, hour, outcome) {
  const s = normalize(saved);
  if (outcome === "waiting" || !HOURS.includes(hour)) return s;
  const was = s[id] || { best: null, tries: 0 };
  const best = outcome === "arrived" && (was.best == null || hour > was.best) ? hour : was.best;
  return { ...s, [id]: { best, tries: was.tries + 1 } };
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

/** The sentences of a finished walk: {verdict, km (for a dry walk), record (once the stage has been arrived at)}. */
export function sentences(stage, result, best, latest) {
  const verdict = result.outcome === "arrived" ? t("game.agosto.arrived", { to: stage.to })
    : result.outcome === "stopped" ? t("game.agosto.stopped", { town: result.reached })
      : result.outcome === "dry" ? t("game.agosto.dry", { town: result.reached }) : null;
  return {
    verdict,
    km: result.outcome === "dry" ? t("game.agosto.walked", { fig: fig(Math.max(0.1, result.km)) }) : null,
    best: best == null ? null : t("game.agosto.best", { hour: hourText(best) }),
    latest: best == null ? null : latest == null ? t("game.agosto.none") : t("game.agosto.latest", { hour: hourText(latest) }),
  };
}

/** The share line: where the walk set off, at what hour, how it ended, and the game's link. */
export function shareText(stage, hour, result, url) {
  const key = { arrived: "game.agosto.share.arrived", stopped: "game.agosto.share.stopped", dry: "game.agosto.share.dry" }[result.outcome];
  return [t(key, { from: stage.from, to: stage.to, town: result.reached, hour: hourText(hour) }), url].filter(Boolean).join("\n");
}

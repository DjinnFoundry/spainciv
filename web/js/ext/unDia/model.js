// «Un día en España»'s rules, without the DOM (ext/unDia/index.js draws them; tests/test_un_dia_js.py runs them in
// node): the slots and their clock times, which hex belongs to which survey unit, the values of a view, the verdicts
// against the rest of Spain, the headline's one rounded figure (A129), and the midday meal against the mean solar
// noon of each hex («La comida y el sol»). un_dia.json comes from pipeline/build/spain_un_dia.py (docs/DATA_CONTRACTS.md):
// shares and margins in tenths of a point, a verdict per unit and slot ("+", "-", "0"), `community_of` mapping a
// province to its unit (Ceuta and Melilla to one), `lunch` the meal centre of each unit and season in minutes.

export const NATION = "ES";
export const SEASONS = ["summer", "winter"];
export const ABOVE = "+", BELOW = "-";

/** Minutes after midnight at which slot k starts (slot 0 is 06:00; 108 is 00:00). */
export const slotMinutes = (doc, k) => ((toMinutes(doc.first) + doc.step * k) % 1440);

const toMinutes = (hhmm) => {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
};

/** "14:30" of slot k. */
export function slotTime(doc, k) {
  const m = slotMinutes(doc, k);
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
}

/** The slot a link names ("1430" or "14:30"), or null when it is no slot of the file. */
export function parseSlot(value, doc) {
  const m = /^(\d{2}):?(\d{2})$/.exec(String(value ?? ""));
  if (!m) return null;
  const minutes = +m[1] * 60 + +m[2];
  if (+m[1] > 23 || +m[2] > 59 || minutes % doc.step) return null;
  return ((minutes - toMinutes(doc.first) + 1440) % 1440) / doc.step;
}

/** The slot in a link's form ("1430"). */
export const slotSlug = (doc, k) => slotTime(doc, k).replace(":", "");

/** The file's default view, as {slot, activity, day}. */
export const defaultView = (doc) => ({ slot: doc.default.slot, activity: doc.default.activity, day: doc.default.day_type });

/** The view is the file's default, the one lenses.json paints. */
export const isDefault = (doc, view) => {
  const d = defaultView(doc);
  return view.slot === d.slot && view.activity === d.activity && view.day === d.day;
};

/** A time in minutes after midnight to one decimal, as the fold writes it: "14:39,2" (Spanish), "14:39.2". */
export function clockTenths(minutes, lang) {
  const r = Math.round(minutes * 10), whole = Math.floor(r / 10), m = whole % 1440;
  const hhmm = `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  return `${hhmm}${lang === "es" ? "," : "."}${r % 10}`;
}

/** A value a link names, if the list has it, else the fallback. */
export const oneOf = (value, list, fallback) => (list.includes(value) ? value : fallback);

/** Each hex's survey unit (owner → states[o].fips → community_of), null off the land. */
export function cellUnits(doc, owner, states) {
  const byState = states.map((s) => doc.community_of[s.fips ?? s] ?? null);
  return Array.from(owner, (o) => (o >= 0 ? byState[o] : null));
}

/** A unit's share (0..1) and margin (points, 0..100) in a view {slot, activity, day}. */
export function cell(doc, unit, view) {
  const u = doc.units[unit];
  return { share: u.share[view.day][view.activity][view.slot] / 1000,
    margin: u.margin[view.day][view.activity][view.slot] / 10 };
}

/** The share of each hex in a view: its unit's. A fresh array. */
export function viewValues(doc, view, units) {
  const of = {};
  for (const code of Object.keys(doc.units)) of[code] = cell(doc, code, view).share;
  return units.map((u) => (u == null ? null : of[u]));
}

/** A unit's verdict in a view against the rest of Spain: "+", "-" or "0"; null for Spain. */
export const verdictOf = (doc, unit, view) => doc.units[unit].verdict?.[view.day][view.activity][view.slot] ?? null;

/** The units clearly above and below the rest of Spain in a view, highest and lowest first: {above, below}. */
export function verdicts(doc, view) {
  const above = [], below = [];
  for (const code of Object.keys(doc.units)) {
    const v = verdictOf(doc, code, view);
    if (v === ABOVE) above.push(code);
    else if (v === BELOW) below.push(code);
  }
  const share = (c) => cell(doc, c, view).share;
  above.sort((a, b) => share(b) - share(a) || a.localeCompare(b));
  below.sort((a, b) => share(a) - share(b) || a.localeCompare(b));
  return { above, below };
}

const TENTHS = {
  es: ["", "una", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve"],
  en: ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"],
};
const NEAR = 0.01; // within a point of the round figure, no word before it (approx.js NEAR, as a share)

/** A share as people say it, one rounded figure (A129): "cuatro de cada diez", "casi tres de cada diez", "más de una
 *  de cada diez"; near the ends, "casi todos" / "almost everyone", and under one in twenty the percentage with its
 *  word (approx.js approxPct, passed in). {kind, text}: kind "tenths", "all" or "pct". */
export function shareWords(share, lang, approxPct) {
  const l = TENTHS[lang] ? lang : "en";
  if (share >= 0.95) return { kind: "all", text: l === "es" ? "casi todos" : "almost everyone" };
  if (share < 0.05) return { kind: "pct", text: approxPct(share, lang) };
  const n = Math.round(share * 10), gap = n / 10 - share;
  const word = Math.abs(gap) <= NEAR ? "" : gap > 0 ? (l === "es" ? "casi " : "almost ") : (l === "es" ? "más de " : "over ");
  return { kind: "tenths", text: `${word}${TENTHS[l][n]} ${l === "es" ? "de cada diez" : "in ten"}` };
}

// --- «La comida y el sol» ------------------------------------------------------------------------------------------

/** The days of a season as un_dia.json gives them ("2010-04-01" to "2010-09-30"), as {first, last} of {y, m, d}. */
export function seasonDays(doc, season) {
  const parse = (s) => {
    const [y, m, d] = s.split("-").map(Number);
    return { y, m, d };
  };
  const [a, b] = doc.seasons[season];
  return { first: parse(a), last: parse(b) };
}

/** A longitude rounded to 0.01°, the key of the noon cache: 0.01° of longitude moves the noon by 2.4 s. */
export const lonKey = (lon) => Math.round(lon * 100) / 100;

/** Minutes from the mean solar noon of each hex to its unit's meal centre, in a season: `noonOf(cell)` gives the
 *  hex's mean noon (minutes after local midnight). Null off the land. */
export function lunchGaps(doc, season, units, noonOf) {
  return units.map((u, cell) => (u == null ? null : doc.lunch[u][season].centre - noonOf(cell)));
}

/** The domain of the view, the same in both seasons so the shift shows: [−M, M], M the largest gap of either, whole
 *  minutes outward; 0, the meal at solar noon, is the ramp's middle. */
export function lunchDomain(gapsBySeason) {
  let m = 1;
  for (const gaps of gapsBySeason) for (const g of gaps) if (g != null) m = Math.max(m, Math.abs(g));
  m = Math.ceil(m);
  return [-m, m];
}

/** The hexes nearest to and furthest from the sun in a season: {near: {cell, gap}, far: {cell, gap}} by |gap|. */
export function lunchExtremes(gaps) {
  let near = null, far = null;
  gaps.forEach((g, cell) => {
    if (g == null) return;
    if (!near || Math.abs(g) < Math.abs(near.gap)) near = { cell, gap: g };
    if (!far || Math.abs(g) > Math.abs(far.gap)) far = { cell, gap: g };
  });
  return { near, far };
}

/** Minutes as people say them, one rounded figure: "unos 5 minutos", "casi 40 minutos", "casi una hora", "más de hora
 *  y media". Under 50 minutes, to five minutes ("unos" within a minute); from 50, to half hours (no word within three
 *  minutes). The sign is the sentence's to say. */
export function minutesWords(minutes, lang) {
  const m = Math.abs(minutes), es = lang === "es";
  const word = (r, near, exact) => (Math.abs(r - m) <= near ? exact : r > m ? (es ? "casi " : "almost ") : (es ? "más de " : "over "));
  if (m < 50) {
    const r = Math.max(5, Math.round(m / 5) * 5);
    return `${word(r, 1, es ? "unos " : "about ")}${r} ${es ? "minutos" : "minutes"}`;
  }
  const halves = Math.round(m / 30), h = Math.floor(halves / 2), half = halves % 2 === 1;
  const body = es
    ? (h === 1 ? (half ? "hora y media" : "una hora") : `${h} horas${half ? " y media" : ""}`)
    : (h === 1 ? (half ? "an hour and a half" : "an hour") : `${h}${half ? " and a half" : ""} hours`);
  return word(halves * 30, 3, "") + body;
}

/** Spain's meal against the clock change: {same, time} with `time` the rounded "14:40" when both seasons round to the
 *  same ten minutes, else {same: false, summer, winter}. */
export function lunchClock(doc) {
  const round10 = (m) => Math.round(m / 10) * 10;
  const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
  const s = round10(doc.lunch[NATION].summer.centre), w = round10(doc.lunch[NATION].winter.centre);
  return s === w ? { same: true, time: hhmm(s) } : { same: false, summer: hhmm(s), winter: hhmm(w) };
}

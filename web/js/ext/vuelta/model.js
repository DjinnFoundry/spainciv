// «Desde tu última visita» without the DOM (web/js/ext/vuelta/index.js draws it; tests/test_vuelta_js.py runs it in
// node): the stored record, whether the card opens, the visitor's place, and the sentences of the card. The baseline is
// the data the visitor saw (DECISIONS E389): the reservoirs' week, the last day of AEMET's archive and the Padrón year
// stored at the last visit, against those of vuelta.json (docs/DATA_CONTRACTS.md). Only those dates and a place are
// stored; every figure is computed from the current files.
import { t } from "../../i18n.js";
import { approx, num } from "../../approx.js";
import { norm } from "../../app/search.js";
import { int, pct } from "../../format.js";
import { seen as welcomeSeen } from "../welcome/model.js";
import { basinPct, national } from "../embalses/series.js";
import { newIds } from "../novedades/model.js";

export const VERSION = 1;
export const KINDS = ["embalses", "avisos", "padron"];
/** The novedades kinds the card already covers, left out of its count of unopened novedades. */
export const COVERED = new Set(["embalses", "padron"]);
export const storeKey = (product) => `${product}.vuelta`;

const isDay = (s) => typeof s === "string" && /^\d{4}-\d{2}-\d{2}$/.test(s);
const ord = (iso) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 864e5;
const isoOf = (o) => new Date(o * 864e5).toISOString().slice(0, 10);

/** The stored record: {ok, visit}. ok is false when storage cannot be read (blocked or absent): no card then. visit is
 *  null on a first visit or for a value that is not a record of this version. */
export function readVisit(storage, product) {
  let raw;
  try {
    if (!storage) return { ok: false, visit: null };
    raw = storage.getItem(storeKey(product));
  } catch {
    return { ok: false, visit: null };
  }
  try {
    const v = JSON.parse(raw || "null");
    if (v?.v !== VERSION || !isDay(v.at) || typeof v.seen !== "object" || !v.seen) return { ok: true, visit: null };
    const home = typeof v.home?.geoid === "string" ? { geoid: v.home.geoid } : null;
    return { ok: true, visit: { v: VERSION, at: v.at, seen: v.seen, home } };
  } catch {
    return { ok: true, visit: null };
  }
}

/** Store the record; false when the storage refuses. */
export function writeVisit(storage, product, visit) {
  try {
    storage.setItem(storeKey(product), JSON.stringify(visit));
    return true;
  } catch {
    return false;
  }
}

/** The visitor's calendar day: "YYYY-MM-DD" in local time. */
export const localDay = (d = new Date()) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

/** The record written when the card closes (or nothing moved, or on a first visit): today's date, the data of this
 *  build as seen, the place kept. */
export const nextVisit = (visit, doc, today) => ({ v: VERSION, at: today, seen: { ...doc.vintages }, home: visit?.home ?? null });

/** Which series moved past what the visitor saw: {embalses, avisos, padron}. A kind the record lacks has not moved. */
export function moved(vintages, seen) {
  const out = {};
  for (const k of KINDS) out[k] = seen?.[k] != null && vintages?.[k] != null && vintages[k] > seen[k];
  return out;
}
export const anyMoved = (m) => KINDS.some((k) => m[k]);

/** The hash keys of a plain visit: the interface language and the camera, which the app writes into the URL after any
 *  pan or zoom, so a reloaded, restored or pinned tab carries it (DECISIONS A139). */
const PLAIN_KEYS = new Set(["lang", "at"]);

/** Whether the link opens a view of its own (a lens, a place, the game, a panel): any hash key but the language and the
 *  camera. «Por dónde empezar» counts the camera as a view (welcome/model.js linkHasState); this card does not. */
export function linkHasView(hash) {
  try {
    return [...new URLSearchParams(String(hash || "").replace(/^#/, "")).keys()].some((k) => k && !PLAIN_KEYS.has(k));
  } catch {
    return false;
  }
}

/** Whether the card may open by itself: a record exists, the link has no view (`linkHasView`), «Por dónde empezar»
 *  was closed (on a page that has it), and some series moved. It opens only if some line then has news (`hasNews`). */
export function shouldOpen({ hash, storage, product, doc, welcome = true }) {
  const { ok, visit } = readVisit(storage, product);
  if (!ok || !visit || !doc || linkHasView(hash)) return false;
  if (welcome && !welcomeSeen(storage, product)) return false;
  return anyMoved(moved(doc.vintages, visit.seen));
}

// --- the place ------------------------------------------------------------------------------------------------------

// The place is a municipality, stored by its INE code (DECISIONS E390). vuelta_padron.json gives its warning zone and
// basin, from its main town's point (E390), and its hex, the one holding that town, which for 4311 of the 8132
// municipalities is a hex that another municipality owns.
const indexes = new WeakMap();
// A leading article the search skips, as in «A Coruña», «L'Hospitalet», «Es Mercadal» (after norm()).
const ARTICLE = /^(?:a|o|os|as|el|la|los|las|l|les|els|es|sa|ses) (?=\S)/;
/** The names a municipality is found by: each part of a name in two languages («Donostia/San Sebastián»), with and
 *  without its leading article, normalised. */
const keysOf = (name) => String(name).split("/").map(norm).filter(Boolean).flatMap((n) => (ARTICLE.test(n) ? [n, n.replace(ARTICLE, "")] : [n]));
/** geoid → index in raw.counties, province code → index in raw.states, and each municipality's search keys. */
function indexOf(raw) {
  let ix = indexes.get(raw);
  if (!ix) {
    ix = { county: new Map(raw.counties.map((c, k) => [c.geoid, k])), state: new Map(raw.states.map((s, k) => [s.fips, k])),
           keys: raw.counties.map((c) => keysOf(c.name)) };
    indexes.set(raw, ix);
  }
  return ix;
}

/** The stored place in this build: {geoid, county, name, state, province, cell, zone, basin}, or null for a code the
 *  map no longer has. zone is its land zone in avisos.json and basin its basin in embalses.json (-1 for none); cell,
 *  zone and basin are -1 without vuelta_padron.json (`detail`). */
export function homeOf(raw, stored, detail = null) {
  const county = typeof stored?.geoid === "string" ? indexOf(raw).county.get(stored.geoid) : undefined;
  if (county === undefined) return null;
  const c = raw.counties[county], state = indexOf(raw).state.get(c.geoid.slice(0, 2)) ?? -1;
  const at = (k) => detail?.[k]?.[county] ?? -1;
  return { geoid: c.geoid, county, name: c.name, state, province: raw.states[state]?.name ?? null,
           cell: at("cell"), zone: at("zone"), basin: at("basin") };
}

/** How the card names the place: «Toledo», «Oleiros (A Coruña)». */
export const placeLabel = (name, province) => (province && province !== name ? `${name} (${province})` : name);

/** The municipalities a tap on `cell` can mean, as records ({geoid}): the hex's owner, then those whose main town is in
 *  it, most residents first. A city banner's tap means its city (`city.id` is its municipality's INE code). */
export function homesAt(raw, detail, cell, city = null) {
  const { county } = indexOf(raw);
  if (city && county.has(city.id)) return [{ geoid: city.id }];
  if (!(cell >= 0 && cell < raw.county.length)) return [];
  const owner = raw.county[cell], pop = (k) => detail?.now?.[k] ?? 0;
  const inside = (detail?.cell ?? []).reduce((a, c, k) => (c === cell && k !== owner && a.push(k), a), []).sort((a, b) => pop(b) - pop(a));
  return [...(raw.counties[owner] ? [owner] : []), ...inside].map((k) => ({ geoid: raw.counties[k].geoid }));
}

/** The municipalities whose name matches `query` (accents and case aside), as the top bar's search orders them: name
 *  prefix, then word prefix, then anywhere; ties by residents. Each part of a name in two languages is a name of its
 *  own, and a leading article does not count for the prefix («coruna» finds A Coruña before Coruña del Conde). At most
 *  `max`, as records ({geoid}). */
export function searchHomes(raw, detail, query, max = 8) {
  const q = norm(query);
  if (!q) return [];
  const rank = (n) => (n.startsWith(q) ? 0 : ` ${n}`.includes(` ${q}`) ? 1 : n.includes(q) ? 2 : 3);
  const hits = [];
  indexOf(raw).keys.forEach((keys, k) => {
    const s = Math.min(...keys.map(rank));
    if (s < 3) hits.push([s, -(detail?.now?.[k] ?? 0), k]);
  });
  hits.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
  return hits.slice(0, max).map(([, , k]) => ({ geoid: raw.counties[k].geoid }));
}

/** The hexes of municipality `county`. */
export const countyCells = (raw, county) => raw.county.reduce((a, k, c) => (k === county && a.push(c), a), []);

// --- the series -----------------------------------------------------------------------------------------------------

/** The index of the last week of `dates` on or before `iso`; the first week for a day before the series. */
export function weekAtOrBefore(dates, iso) {
  let i = 0;
  for (let k = 0; k < dates.length && dates[k] <= iso; k++) i = k;
  return i;
}

/** The warning days after `seenEnd` up to the archive's end, for land zone `zone` (or Spain, -1): {days, red, windowed,
 *  spain}, the days as ISO dates, ascending. windowed when the gap is longer than the file's window, so the line speaks
 *  of the last year. */
export function warnDays(doc, zone, seenEnd) {
  const w = doc.avisos, block = (zone >= 0 && w.zones[zone]) || w.spain, end = ord(w.end);
  const gap = end - ord(seenEnd);
  const pick = (offs) => offs.filter((x) => x < gap).sort((a, b) => b - a).map((x) => isoOf(end - x));
  return { days: pick(block.o), red: pick(block.r), windowed: gap > w.days, spain: block === w.spain };
}

/** The Padrón figures for the place: {scope: "municipality" | "province" | "spain", name, now, change, before}. A
 *  municipality without both years falls back to its province, and that to Spain. */
export function padronLine(doc, detail, home, raw) {
  const spain = doc.padron.spain;
  if (home && detail) {
    const now = detail.now[home.county], change = detail.change[home.county];
    if (now != null && change != null) return { scope: "municipality", name: home.name, now, change, before: now - change };
    const p = detail.states?.[home.state];
    if (p && p[1] != null) return { scope: "province", name: home.province, now: p[0], change: p[1], before: p[0] - p[1] };
  }
  return { scope: "spain", name: null, now: spain[0], change: spain[0] - spain[1], before: spain[1] };
}

// --- the sentences --------------------------------------------------------------------------------------------------

/** A date as the card writes it: "29 de noviembre de 2026" / "29 November 2026", or without the year ("5 de octubre")
 *  when `year` is false. */
export const dayText = (iso, locale, year = true) =>
  new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", ...(year ? { year: "numeric" } : {}), timeZone: "UTC" })
    .format(new Date(`${iso}T00:00:00Z`));

/** A rounded count with the plural it takes: {n, w} for t() ("0 days" takes the plural; one is its own sentence). */
const counted = (x, lang) => ({ n: x, w: x === 0 ? "0" : approx(x, lang) });

/** A change in points (one decimal, as the fold) with its plural: one decimal below ten («2,9 puntos», as the fold
 *  writes the shares; a whole point is up to a third of such a change), the whole ones in words («un punto», «tres
 *  puntos»), and from ten on as approx() rounds («más de once puntos»). */
export function pointsText(x, lang) {
  if (x === 0) return { n: 0, w: "0" }; // the sentence says they stayed where they were
  if (x === 1) return { n: 1, w: lang === "es" ? "un" : "one" };
  if (x < 10 && !Number.isInteger(x)) return { n: 2, w: num(x, 1, lang) };
  return { n: 2, w: approx(x, lang) };
}

function embalsesLine(ctx) {
  const { seen, home, embalses: e, lang, locale } = ctx;
  const latest = e.dates.length - 1, then = weekAtOrBefore(e.dates, seen.embalses);
  const reported = (x) => x.actual[then] != null && x.actual[latest] != null;
  const own = home && home.basin >= 0 ? home.basin : -1;
  const b = own >= 0 && reported(e.basins[own]) ? own : -1; // a basin with no figure in one of the weeks: Spain's
  // Spain sums the basins with a figure in both weeks, so the two weeks add up the same reservoirs.
  const both = e.basins.filter(reported);
  const at = (i) => (b >= 0 ? { actual: e.basins[b].actual[i], capacity: e.basins[b].capacity[i], pct: basinPct(e.basins[b], i) }
    : national(both, i));
  const a = at(then), z = at(latest);
  const shown = (v) => +(100 * v.pct).toFixed(1), points = +(shown(z) - shown(a)).toFixed(1); // the fold's shares
  const where = b >= 0 ? "basin" : "spain";
  const sign = points === 0 ? "same" : points > 0 ? "up" : "down";
  const text = t(`vuelta.embalses.${where}.${sign}`, { basin: b >= 0 ? e.basins[b].name : "", ...pointsText(Math.abs(points), lang) });
  const week = (i, v) => t("vuelta.embalses.week", { date: dayText(e.dates[i], locale), pct: pct(v.pct, 1), actual: int(v.actual), capacity: int(v.capacity) });
  const ficha = [week(then, a), week(latest, z)];
  // A place outside every basin (the islands, Ceuta, Melilla): the line is not about it, so it is no news and goes last.
  // Without vuelta_padron.json (no hex) the place is unknown, not outside.
  const outside = !!home && home.cell >= 0 && own < 0;
  if (outside) ficha.push(t("vuelta.embalses.noBasin", { place: home.name }));
  else if (own >= 0 && b < 0) ficha.push(t("vuelta.embalses.noReport", { basin: e.basins[own].name }));
  if (b < 0 && both.length < e.basins.length) ficha.push(t("vuelta.embalses.partial"));
  if (e.provisional) ficha.push(t("vuelta.embalses.provisional"));
  const cells = b >= 0 ? e.basins[b].cells : e.basins.flatMap((x) => x.cells);
  return { kind: "embalses", news: points !== 0 && !outside, last: outside, text, ficha, source: "boletin_hidrologico",
           go: { cells, open: { lens: "embalses", semana: e.dates[latest] } } };
}

/** Above this many days the fold counts them per month instead of listing them. */
export const LIST_DAYS = 15;

/** The fold's sentence of the days: each day when there are few («5 de octubre, 6 de octubre (rojo)»), else the count
 *  per month and the red days (listed when few, else counted). */
function daysText(w, endYear, locale) {
  const day = (d) => dayText(d, locale, d.slice(0, 4) !== endYear), red = new Set(w.red);
  if (w.days.length <= LIST_DAYS) {
    return t("vuelta.avisos.days", { days: w.days.map((d) => (red.has(d) ? t("vuelta.avisos.red", { day: day(d) }) : day(d))).join(", ") });
  }
  const months = new Map();
  for (const d of w.days) months.set(d.slice(0, 7), (months.get(d.slice(0, 7)) ?? 0) + 1);
  const month = (ym) => new Intl.DateTimeFormat(locale, { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${ym}-01T00:00:00Z`));
  const perMonth = [...months].map(([ym, n]) => t("vuelta.avisos.month", { month: month(ym), n })).join("; ");
  const reds = w.red.length <= LIST_DAYS ? w.red.map(day).join(", ") : String(w.red.length);
  return t("vuelta.avisos.months", { months: perMonth }) + (w.red.length ? ` ${t(w.red.length <= LIST_DAYS ? "vuelta.avisos.redDays" : "vuelta.avisos.redCount", { days: reds })}` : "");
}

function avisosLine(ctx) {
  const { doc, seen, home, avisos, lang, locale } = ctx;
  const zone = home && avisos ? home.zone : -1;
  const w = warnDays(doc, zone, seen.avisos);
  const n = w.days.length, where = w.spain ? "spain" : "zone";
  const lead = w.windowed ? t("vuelta.avisos.year") : "";
  const text = t(`vuelta.avisos.${where}.${n ? "some" : "none"}`, { lead, zone: w.spain ? "" : avisos.zones[zone].name, ...counted(n, lang) });
  const ficha = [];
  const end = doc.avisos.end, endYear = end.slice(0, 4);
  if (n) ficha.push(daysText(w, endYear, locale));
  const from = w.windowed ? isoOf(ord(end) - doc.avisos.days + 1) : seen.avisos;
  ficha.push(w.windowed ? t("vuelta.avisos.window", { from: dayText(from, locale), end: dayText(end, locale) })
    : t("vuelta.avisos.span", { from: dayText(from, locale), end: dayText(end, locale) }));
  // An archive gap after the baseline: those days may be missing, not free of warnings.
  for (const [a, b] of doc.avisos.gaps ?? []) {
    if (w.windowed ? b >= from : b > from) ficha.push(t(a === b ? "vuelta.avisos.gap1" : "vuelta.avisos.gap", { from: dayText(a, locale), to: dayText(b, locale) }));
  }
  if (home && avisos && w.spain) ficha.push(t("vuelta.avisos.noZone", { place: home.name }));
  if (avisos?.note) ficha.push(avisos.note);
  // The lens opens on the year of the latest day listed (the window can start the year before).
  const year = n ? w.days[n - 1].slice(0, 4) : endYear;
  if (n && w.days[0].slice(0, 4) !== year) ficha.push(t("vuelta.avisos.lensYear", { year }));
  return { kind: "avisos", news: n > 0, text, ficha, source: "aemet_avisos", go: { cells: w.spain ? [] : avisos.zones[zone].cells, open: { lens: "avisos", avisos_anio: year } } };
}

function padronOf(ctx) {
  const { doc, home, padron, raw, lang } = ctx;
  const p = padronLine(doc, padron, home, raw), y = doc.padron.year;
  const sign = p.change > 0 ? "up" : p.change < 0 ? "down" : "same";
  const place = p.scope === "municipality" ? p.name : p.scope === "province" ? t("vuelta.padron.province", { name: p.name }) : t("vuelta.padron.spain");
  const text = t(`vuelta.padron.${sign}`, { year: y, place, ...counted(Math.abs(p.change), lang) });
  const ficha = [t("vuelta.padron.figures", { place: p.name ?? t("vuelta.padron.spain"), now: int(p.now), year: y, before: int(p.before), previous: y - 1 })];
  if (home && p.scope !== "municipality") ficha.push(t(`vuelta.padron.fallback.${p.scope}`, { place: home.name }));
  ficha.push(t("vuelta.padron.compare"));
  // The flight shows the place; no lens shows a year's change in residents, so the map keeps the one it has.
  const own = p.scope === "municipality" ? countyCells(raw, home.county) : [];
  const go = p.scope === "municipality" ? { cells: own.length ? own : home.cell >= 0 ? [home.cell] : [] } : p.scope === "province" ? { states: [home.state] } : {};
  return { kind: "padron", news: true, text, ficha, source: "ine_padron", go };
}

/** Whether the card has something to say: warning days, a reservoir change that is not 0,0 or a new Padrón (E389). */
export const hasNews = (shown) => shown.lines.some((l) => l.news);

/** The card's lines for the stored baseline `seen`: [{kind, news, text, ficha, source, go}] for each series that moved and
 *  has its file loaded (a line about somewhere else than the place, `last`, after the others), then {unopened}
 *  novedades (outside the kinds the card covers), counted only alongside a line. go is {cells, states, open} (open: the
 *  hash params of a lens with its own panel) or {cells, states}, a flight that leaves the lens as it is. */
export function lines(ctx) {
  const m = moved(ctx.doc.vintages, ctx.seen);
  const out = [];
  if (m.embalses && ctx.embalses) out.push(embalsesLine(ctx));
  if (m.avisos) out.push(avisosLine(ctx));
  if (m.padron && (ctx.padron || !ctx.home)) out.push(padronOf(ctx));
  out.sort((x, y) => !!x.last - !!y.last); // stable: the others keep their order
  const nov = ctx.novedades ?? [], read = ctx.novSeen;
  const unopened = out.length && read?.ok && !read.first ? newIds(nov.filter((it) => !COVERED.has(it.kind)), read.seen).length : 0;
  return { lines: out, unopened };
}

/** The sentence of the unopened novedades. */
export const novedadesText = (n, lang) => t("vuelta.novedades", counted(n, lang));

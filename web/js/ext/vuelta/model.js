// «Desde tu última visita» without the DOM (web/js/ext/vuelta/index.js draws it; tests/test_vuelta_js.py runs it in
// node): the stored record, whether the card opens, the visitor's place, and the sentences of the card. The baseline is
// the data the visitor saw (DECISIONS E389): the reservoirs' week, the last day of AEMET's archive and the Padrón year
// stored at the last visit, against those of vuelta.json (docs/DATA_CONTRACTS.md). Only those dates and a place are
// stored; every figure is computed from the current files.
import { t } from "../../i18n.js";
import { approx, about } from "../../approx.js";
import { int, pct } from "../../format.js";
import { linkHasState, seen as welcomeSeen } from "../welcome/model.js";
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
    const home = Number.isInteger(v.home?.cell) && typeof v.home?.geoid === "string" ? { cell: v.home.cell, geoid: v.home.geoid } : null;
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

/** Whether the card opens by itself: a record exists, the link has no view state, «Por dónde empezar» was closed (on a
 *  page that has it), and some series moved. */
export function shouldOpen({ hash, storage, product, doc, welcome = true }) {
  const { ok, visit } = readVisit(storage, product);
  if (!ok || !visit || !doc || linkHasState(hash)) return false;
  if (welcome && !welcomeSeen(storage, product)) return false;
  return anyMoved(moved(doc.vintages, visit.seen));
}

// --- the place ------------------------------------------------------------------------------------------------------

/** The stored place checked against this build's grid: {cell, geoid, county, name, state, province}, or null when the
 *  hex is gone or now belongs to another municipality. */
export function homeOf(raw, stored) {
  if (!stored || !Number.isInteger(stored.cell) || stored.cell < 0 || stored.cell >= raw.county.length) return null;
  const county = raw.county[stored.cell], c = raw.counties[county];
  if (!c || c.geoid !== stored.geoid) return null;
  const state = raw.owner[stored.cell];
  return { cell: stored.cell, geoid: c.geoid, county, name: c.name, state, province: raw.states[state]?.name ?? null };
}

/** The record's place for a tapped hex: {cell, geoid}, or null off every municipality. */
export function homeAt(raw, cell) {
  const c = cell >= 0 ? raw.counties[raw.county[cell]] : null;
  return c ? { cell, geoid: c.geoid } : null;
}

/** The hexes of municipality `county`. */
export const countyCells = (raw, county) => raw.county.reduce((a, k, c) => (k === county && a.push(c), a), []);

/** The Boletín basin holding the hex, or -1 (the islands, Ceuta and Melilla are in none). */
export const basinOf = (embalses, cell) => embalses.basins.findIndex((b) => b.cells.includes(cell));

/** The land warning zone of avisos.json holding the hex, or -1. */
export const zoneOf = (avisos, cell) => avisos.zones.findIndex((z) => !z.coastal && z.cells.includes(cell));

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

/** A rounded figure with the plural it takes: {n, w} for t() ("0,4 puntos" and "0 days" take the plural). */
const counted = (x, lang) => ({ n: x >= 1 ? about(x) : 0, w: x === 0 ? "0" : approx(x, lang) });

function embalsesLine(ctx) {
  const { doc, seen, home, embalses: e, lang, locale } = ctx;
  const latest = e.dates.length - 1, then = weekAtOrBefore(e.dates, seen.embalses);
  let b = home ? basinOf(e, home.cell) : -1;
  const at = (i) => (b >= 0 ? { actual: e.basins[b].actual[i], capacity: e.basins[b].capacity[i], pct: basinPct(e.basins[b], i) }
    : national(e.basins, i));
  if (b >= 0 && (at(latest).pct == null || at(then).pct == null)) b = -1; // a basin with no report that week
  const a = at(then), z = at(latest), points = Math.round(1000 * (z.pct - a.pct)) / 10; // to the fold's one decimal
  const where = b >= 0 ? "basin" : "spain";
  const sign = points === 0 ? "same" : points > 0 ? "up" : "down";
  const text = t(`vuelta.embalses.${where}.${sign}`, { basin: b >= 0 ? e.basins[b].name : "", ...counted(Math.abs(points), lang) });
  const week = (i, v) => t("vuelta.embalses.week", { date: dayText(e.dates[i], locale), pct: pct(v.pct, 1), actual: int(v.actual), capacity: int(v.capacity) });
  const ficha = [week(then, a), week(latest, z)];
  if (home && b < 0) ficha.push(t("vuelta.embalses.noBasin", { place: home.name }));
  if (e.provisional) ficha.push(t("vuelta.embalses.provisional"));
  const cells = b >= 0 ? e.basins[b].cells : e.basins.flatMap((x) => x.cells);
  return { kind: "embalses", text, ficha, source: "boletin_hidrologico", go: { cells, open: { lens: "embalses", semana: e.dates[latest] } } };
}

function avisosLine(ctx) {
  const { doc, seen, home, avisos, lang, locale } = ctx;
  const zone = home && avisos ? zoneOf(avisos, home.cell) : -1;
  const w = warnDays(doc, zone, seen.avisos);
  const n = w.days.length, where = w.spain ? "spain" : "zone";
  const lead = w.windowed ? t("vuelta.avisos.year") : "";
  const text = t(`vuelta.avisos.${where}.${n ? "some" : "none"}`, { lead, zone: w.spain ? "" : avisos.zones[zone].name, ...counted(n, lang) });
  const red = new Set(w.red);
  const ficha = [];
  const endYear = doc.avisos.end.slice(0, 4), day = (d) => dayText(d, locale, d.slice(0, 4) !== endYear);
  if (n) ficha.push(t("vuelta.avisos.days", { days: w.days.map((d) => (red.has(d) ? t("vuelta.avisos.red", { day: day(d) }) : day(d))).join(", ") }));
  ficha.push(w.windowed ? t("vuelta.avisos.window", { from: dayText(isoOf(ord(doc.avisos.end) - doc.avisos.days + 1), locale), end: dayText(doc.avisos.end, locale) })
    : t("vuelta.avisos.span", { from: dayText(seen.avisos, locale), end: dayText(doc.avisos.end, locale) }));
  if (home && w.spain) ficha.push(t("vuelta.avisos.noZone", { place: home.name }));
  if (avisos?.note) ficha.push(avisos.note);
  return { kind: "avisos", text, ficha, source: "aemet_avisos", go: { cells: w.spain ? [] : avisos.zones[zone].cells, open: { lens: "avisos", avisos_anio: endYear } } };
}

function padronOf(ctx) {
  const { doc, home, padron, raw, lang, novedades } = ctx;
  const p = padronLine(doc, padron, home, raw), y = doc.padron.year;
  const sign = p.change > 0 ? "up" : p.change < 0 ? "down" : "same";
  const place = p.scope === "municipality" ? p.name : p.scope === "province" ? t("vuelta.padron.province", { name: p.name }) : t("vuelta.padron.spain");
  const text = t(`vuelta.padron.${sign}`, { year: y, place, ...counted(Math.abs(p.change), lang) });
  const ficha = [t("vuelta.padron.figures", { place: p.name ?? t("vuelta.padron.spain"), now: int(p.now), year: y, before: int(p.before), previous: y - 1 })];
  if (home && p.scope !== "municipality") ficha.push(t(`vuelta.padron.fallback.${p.scope}`, { place: home.name }));
  ficha.push(t("vuelta.padron.compare"));
  const lens = novedades?.find((it) => String(it.id).startsWith("padron-"))?.lens ?? null;
  const go = p.scope === "municipality" ? { cells: countyCells(raw, home.county) } : p.scope === "province" ? { states: [home.state] } : {};
  return { kind: "padron", text, ficha, source: "ine_padron", go: { ...go, lens } };
}

/** The card's lines for the stored baseline `seen`: [{kind, text, ficha, source, go}] for each series that moved and
 *  has its file loaded, then {unopened} novedades (outside the kinds the card covers), counted only alongside a line.
 *  go is {cells, states, open} (the hash params of a lens with its own panel) or {cells, states, lens}. */
export function lines(ctx) {
  const m = moved(ctx.doc.vintages, ctx.seen);
  const out = [];
  if (m.embalses && ctx.embalses) out.push(embalsesLine(ctx));
  if (m.avisos) out.push(avisosLine(ctx));
  if (m.padron && (ctx.padron || !ctx.home)) out.push(padronOf(ctx));
  const nov = ctx.novedades ?? [], read = ctx.novSeen;
  const unopened = out.length && read?.ok && !read.first ? newIds(nov.filter((it) => !COVERED.has(it.kind)), read.seen).length : 0;
  return { lines: out, unopened };
}

/** The sentence of the unopened novedades. */
export const novedadesText = (n, lang) => t("vuelta.novedades", counted(n, lang));

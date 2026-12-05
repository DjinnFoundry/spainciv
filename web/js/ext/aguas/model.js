// The bathing waters' rules, without the DOM (web/js/ext/aguas/index.js draws them; tests/test_aguas_js.py tests
// them). aguas.json (pipeline/build/spain_aguas.py, docs/DATA_CONTRACTS.md) holds its points as columns; points(doc)
// turns them into one object per point: {k, code, name, place, kind: 0 sea | 1 inland, x, y, cell, cls: 0-4,
// cls2024: 0-4 | null, samples, first, last}.
import { approx } from "../../approx.js";
import { t, lang } from "../../i18n.js";
import { dayMonth, int, localeNum } from "../../format.js";

export const CLASSES = ["excelente", "buena", "suficiente", "insuficiente", "sin_clasificar"];
export const POOR = 3; // «insuficiente»
export const UNCLASSIFIED = 4;
// Map convention (DECISIONS E457), not the Ministry's: greens for the two classes that meet the directive's good marks
// (not blues, which a coastal hex would share with the sea), ochre for the minimum, red for the class that fails it,
// grey for the unclassified.
export const COLORS = ["#2f9a6c", "#9cc96b", "#e0a83a", "#c0392b", "#8b9096"];
export const FILTERS = ["todas", "mar", "interior"]; // the chips; todas is every point
const KIND = { mar: 0, interior: 1 };
const WORST = [3, 2, 1, 0]; // worst first; «sin clasificar» only when a hex has nothing else
// Drawn first to last, so the worst class stays on top: the unclassified, then excellent up to poor.
const DRAW_RANK = [1, 2, 3, 4, 0];
export const HEX_LISTED = 3; // a hex's tooltip lists this many of its points

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
/** A class's name inside a sentence («excelente»), and as a heading or legend entry («Excelente»). */
export const className = (c) => t(`aguas.class.${CLASSES[c]}`);
export const classTitle = (c) => cap(className(c));

/** One object per point of aguas.json, in its column order (the index `near` uses). */
export function points(doc) {
  const c = doc.points;
  return c.code.map((code, k) => ({
    k, code, name: c.name[k], place: doc.places[c.municipality[k]], kind: c.kind[k], x: c.x[k], y: c.y[k],
    cell: c.cell[k], cls: c.class[k], cls2024: c.class_2024[k], samples: c.samples[k], first: c.first[k], last: c.last[k],
  }));
}

/** A filter from the URL, or null. */
export const parseFilter = (v) => (FILTERS.includes(v) ? v : null);

/** The points of a filter: all, the sea's or the inland ones. Works on unplaced points too (they have `kind`). */
export const shown = (list, filter) => (filter === "todas" ? list : list.filter((p) => p.kind === KIND[filter]));

/** The class a hex takes: the worst of its points, «sin clasificar» only when that is all it has; null without any. */
export function worst(classes) {
  const have = new Set(classes);
  return WORST.find((c) => have.has(c)) ?? (have.size ? UNCLASSIFIED : null);
}

/** cell → its points, worst first, then by name. */
export function byCell(list) {
  const out = new Map();
  for (const p of list) {
    if (!out.has(p.cell)) out.set(p.cell, []);
    out.get(p.cell).push(p);
  }
  const rank = (c) => (c === UNCLASSIFIED ? -1 : c);
  for (const here of out.values()) here.sort((a, b) => rank(b.cls) - rank(a.cls) || a.name.localeCompare(b.name));
  return out;
}

/** The lens values: each hex with points takes worst() of theirs; the others stay null. */
export function hexValues(list, n) {
  const out = new Array(n).fill(null);
  for (const [cell, here] of byCell(list)) out[cell] = worst(here.map((p) => p.cls));
  return out;
}

/** The points in drawing order: the worst classes last, on top. */
export const drawOrder = (list) => [...list].sort((a, b) => DRAW_RANK[a.cls] - DRAW_RANK[b.cls] || a.k - b.k);

const kindText = (kind) => t(kind === 0 ? "aguas.kind.sea" : "aguas.kind.inland");

/** A hex's tooltip lines: up to HEX_LISTED of its points and «y N más»; a hex without points names the nearest point
 *  of any kind (aguas.json's `near`, great-circle km from the hex centre). Under a filter (`cells` holds only its
 *  points), a hex with only the hidden kind says so, and a nearest point of the hidden kind is left out. `all` is
 *  points(doc). */
export function hexTip(doc, all, cells, i, filter = "todas") {
  const here = cells.get(i);
  if (here) {
    const lines = here.slice(0, HEX_LISTED).map((p) => t("aguas.tip.hexPoint", { name: p.name, cls: className(p.cls) }));
    if (here.length > HEX_LISTED) {
      const n = here.length - HEX_LISTED;
      lines.push(t("aguas.tip.more", { n, count: int(n) }));
    }
    return lines;
  }
  if (filter !== "todas") {
    const hidden = all.find((p) => p.cell === i);
    if (hidden) return [t(hidden.kind === 0 ? "aguas.tip.onlySea" : "aguas.tip.onlyInland")];
  }
  const k = doc.near.point[i];
  if (k == null) return [];
  const p = all[k];
  if (filter !== "todas" && p.kind !== KIND[filter]) return [];
  return [t(p.kind === 0 ? "aguas.tip.nearest.sea" : "aguas.tip.nearest.inland", { km: int(doc.near.km[i]) }),
    t("aguas.tip.nearestPoint", { name: p.name, place: p.place, cls: className(p.cls) })];
}

/** Why a point is off the map, with the distance the rule uses from aguas.json (spain_aguas.MUNI_KM, STATION_KM). */
export function whyText(doc, why) {
  const km = { municipality: doc.rules.muni_km, province: doc.rules.station_km }[why];
  return t(`aguas.why.${why}`, km == null ? {} : { km: localeNum(km) });
}

/** The change from 2024, or null when there is none to tell (the same class, or no 2024 class for the point). */
export function changeText(p, year) {
  const was = p.cls2024;
  if (was == null || was === p.cls) return null;
  const vars = { cls: className(was), year };
  if (was === UNCLASSIFIED || p.cls === UNCLASSIFIED) return t("aguas.tip.was", vars);
  return t(p.cls > was ? "aguas.tip.down" : "aguas.tip.up", vars);
}

const dateOf = (iso) => {
  const [, m, d] = iso.split("-").map(Number);
  return dayMonth(m, d);
};

/** A point's tooltip as plain lines: its name, where it is, its class, the change from 2024, its samples and, last,
 *  where the class comes from, or for an unclassified point the rule's minimum of samples (no guess at the cause). */
export function markLines(doc, p) {
  const lines = [p.name, `${p.place} · ${kindText(p.kind)}`,
    t("aguas.tip.class", { year: doc.season, cls: className(p.cls) })];
  const change = changeText(p, doc.season - 1);
  if (change) lines.push(change);
  lines.push(p.samples
    ? t("aguas.tip.samples", { n: p.samples, count: int(p.samples), year: doc.season, first: dateOf(p.first), last: dateOf(p.last) })
    : t("aguas.tip.noSamples", { year: doc.season }));
  lines.push(p.cls === UNCLASSIFIED ? t("aguas.tip.unclassified")
    : t("aguas.tip.source", { from: doc.season - 3, to: doc.season }));
  return lines;
}

/** How many points of each class the report counts in a season, at sea, inland or both (Tablas 37-39). */
export function seasonCounts(doc, year, filter) {
  const tot = doc.totals[String(year)];
  const scopes = filter === "mar" ? ["sea"] : filter === "interior" ? ["inland"] : ["sea", "inland"];
  return CLASSES.map((c) => scopes.reduce((s, k) => s + tot[k][c], 0));
}

/** One sentence per class, one rounded figure each (DECISIONS A128, A129): «Casi dos mil puntos con agua excelente,
 *  menos que en 2024.» */
export function countSentences(doc, filter) {
  const now = seasonCounts(doc, doc.season, filter), before = seasonCounts(doc, doc.season - 1, filter);
  const year = doc.season - 1, l = lang();
  return CLASSES.map((c, k) => {
    if (!now[k]) return t(`aguas.count.none.${c}`);
    const change = t(now[k] > before[k] ? "aguas.count.more" : now[k] < before[k] ? "aguas.count.fewer" : "aguas.count.same", { year });
    return cap(t(`aguas.count.${c}`, { n: now[k], count: approx(now[k], l), change }));
  });
}

/** The exact figures of the report (Tabla 39 and the season before) for the «Ficha» fold: per class, sea, inland and
 *  total of the season and the total of the season before; and the totals row. */
export function ficha(doc) {
  const now = doc.totals[String(doc.season)], before = doc.totals[String(doc.season - 1)];
  const row = (c) => [now.sea[c], now.inland[c], now.sea[c] + now.inland[c], before.sea[c] + before.inland[c]];
  const rows = CLASSES.map((c, k) => ({ cls: k, values: row(c) }));
  const total = [0, 1, 2, 3].map((j) => rows.reduce((s, r) => s + r.values[j], 0));
  return { rows, total };
}

/** The line «¿A cuánto la playa?» adds to a hex's tooltip: the nearest sea point classed excellent, great-circle km
 *  from the hex centre (aguas.json's near_excellent_sea); "" when the hex has none on its side of the inset. */
export function nearestExcellentLine(doc, i) {
  const k = doc.near_excellent_sea.point[i];
  if (k == null) return "";
  const c = doc.points;
  return t("playa.tip.excellent", { name: c.name[k], place: doc.places[c.municipality[k]], km: int(doc.near_excellent_sea.km[i]) });
}

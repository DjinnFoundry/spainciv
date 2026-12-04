// The rules of the night noise lens on ruido.json (docs/DATA_CONTRACTS.md; pipeline/build/spain_ruido.py, DECISIONS
// E707, E708). No DOM, so tests/test_ruido_js.py runs it in node.
import { lang, t } from "../../i18n.js";
import { approx } from "../../approx.js";
import { fixed } from "../../format.js";

// The legend's steps of the share of the hex at 55 dB or more, in %: a convention of this map (E707). Step 0 is exactly
// 0 (a map reaches the hex, nothing that loud: a pale grey, so it does not read as the dimmed terrain of the hexes
// without a map); step k ≥ 1 holds the shares from LOWER[k] (included, step 1: above 0) up to the next step's.
export const LOWER = [0, 0, 1, 5, 10, 20];
export const COLORS = ["#c3cad6", "#5b5f86", "#8a6aa3", "#bb73a6", "#e3828e", "#ffa77a"];
export const TINY = 0.01; // a share under this, in %, reads «menos del 0,01 %»: two decimals would print 0,00
export const SHOWN = 3; // a hex's tooltip names this many units, then «y n más»

/** The step of a share in % (null stays null). */
export function step(share) {
  if (share == null) return null;
  if (share <= 0) return 0;
  let k = 1;
  while (k + 1 < LOWER.length && share >= LOWER[k + 1]) k++;
  return k;
}

/** The tooltip's first sentence: a hex's share in %, two decimals under 0.1, one above, «menos del 0,01 %» under
 *  TINY (E707). */
export const shareLine = (share) => (share < TINY ? t("ruido.tip.tiny")
  : t("ruido.tip.share", { n: fixed(share, share < 0.1 ? 2 : 1) }));

/** A land hex's share in %: its cell's, 0 when a map reaches it without 55 dB, null where no map does. */
export function shareOf(doc, mapped, i) {
  const c = doc.cells[i];
  if (c) return c.share;
  return mapped.has(i) ? 0 : null;
}

/** The lens's values: each hex's step (null without a map; off land too). */
export function hexValues(doc, n, owner) {
  const mapped = new Set(doc.mapped);
  return Array.from({ length: n }, (_, i) => (owner[i] < 0 ? null : step(shareOf(doc, mapped, i))));
}

/** The source that covers most of a hex's loud area (null for none). */
export function mainSource(cell) {
  const by = Object.entries(cell?.by ?? {}).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  return by.length ? by[0][0] : null;
}

/** A hex's units, the ones with most loud area there first: {shown: [unit], more: n}. */
export function hexUnits(doc, i, shown = SHOWN) {
  const list = (doc.cells[i]?.units ?? []).map((k) => doc.units[k]);
  return { shown: list.slice(0, shown), more: Math.max(0, list.length - shown) };
}

/** The panel's rows: every unit by kind (agglomerations, roads, railways, airports), then by name; never by people
 *  (E708: no ranking of places). */
export const KINDS = ["agglomeration", "road", "rail", "airport"];
export function rows(doc, locale = "es") {
  return doc.units.map((u, k) => ({ ...u, k })).sort((a, b) =>
    KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind) || a.name.localeCompare(b.name, locale) || a.key.localeCompare(b.key));
}

/** The units of one kind, in rows() order. */
export const ofKind = (doc, kind, locale = "es") => rows(doc, locale).filter((u) => u.kind === kind);

/** A unit by its key (a link's), or null. */
export const unitByKey = (doc, key) => doc.units.find((u) => u.key === key) ?? null;

/** A unit's official people at 55 dB or more, one rounded figure (A129). */
export const people = (u) => (u.people_55 > 0 ? approx(u.people_55, lang(), { feminine: true }) : "0");

/** How the map names a unit: «Aglomeración de Zaragoza», «A-2 en Soria, tramo 3» (`province` gives the map's name of
 *  a province code), a line's or an airport's name. */
export function unitName(u, province = (code) => code) {
  if (u.kind === "agglomeration") return t("ruido.unit.agglomeration", { name: u.name });
  if (u.kind !== "road") return u.name;
  const road = u.province ? t("ruido.unit.road", { name: u.name, province: province(u.province) }) : u.name;
  return u.stretch ? t("ruido.unit.stretch", { unit: road, n: u.stretch }) : road;
}

/** The panel's label of each unit of a list: its name, and its map's author when another unit of the list has the same
 *  name (the Generalitat's and the Diputació's maps of one road). */
export function labels(list, province) {
  const names = list.map((u) => unitName(u, province));
  const count = new Map();
  names.forEach((n) => count.set(n, (count.get(n) ?? 0) + 1));
  return names.map((n, k) => (count.get(n) > 1 ? `${n} · ${list[k].author}` : n));
}

/** A unit's tooltip sentence: its own official figure, one per sentence (E708). */
export function unitLine(u, province) {
  const unit = unitName(u, province);
  if (u.people_55 == null) return t("ruido.tip.noFigure", { unit });
  if (u.people_55 === 0) return t("ruido.tip.zero", { unit });
  return t(u.kind === "agglomeration" ? `ruido.tip.agg.${u.source}` : `ruido.tip.${u.kind}`, { unit, n: people(u) });
}

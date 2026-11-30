// The rules of the road traffic lenses that need no canvas (ext/traffic/index.js draws; tests/test_traffic_js.py runs
// this in node): width bands, the lens arrays, the tooltip texts and the commerce advisor's list. traffic.json is
// described in docs/DATA_CONTRACTS.md; a stretch is [road, province, pk_a, pk_b, km, imd, heavy, station code,
// station type, source] (source 0 the State's map, 1 Navarra's), the columns of pipeline/build/spain_traffic.py.
import { t } from "../../i18n.js";
import { esc, int, pct, trimmed } from "../../format.js";
import { linkIndex as sharedIndex, hitLink as sharedHit, zoomFactor } from "../layers/links.js";

const ROAD = 0, PROV = 1, PK_A = 2, PK_B = 3, IMD = 5, HEAVY = 6, STYPE = 8, SRC = 9;
// Per lens: the stretch column it reads, the column of traffic.json links it draws, and the upper ends of the first
// three width bands (DECISIONS E166: the total's group the ten classes of the Ministry's viewer legend, Criterios
// técnicos del Mapa de Tráfico 2024, p. 7, into four; the heavy ones are our convention).
export const METRICS = {
  road_traffic: { col: IMD, link: 2, bands: [5000, 20000, 50000] },
  road_trucks: { col: HEAVY, link: 3, bands: [1000, 3000, 8000] },
};
export const NONE = "n"; // a link with only stretches without a count
export const BANDS = [0, 1, 2, 3];

/** The width band of a value in a lens (0–3), or NONE for no count. */
export function band(v, metric) {
  if (v == null) return NONE;
  const b = METRICS[metric].bands.findIndex((x) => v <= x);
  return b < 0 ? 3 : b;
}

/** Line width in css px by band. */
export const lineWidth = (b, Rpx) => (b === NONE ? 1 : [0.8, 1.4, 2.2, 3.2][b]) * zoomFactor(Rpx);

const value = (doc, k, metric) => doc.segments[k]?.[METRICS[metric].col] ?? null;

/** traffic.json links → [[a, b, band]] for the line pieces of a lens. */
export const lineClasses = (doc, metric) =>
  doc.links.map((l) => [l[0], l[1], band(value(doc, l[METRICS[metric].link], metric), metric)]);

const pk = (v) => trimmed(v, 3);

const share = (s) => s[HEAVY] / s[IMD];
const odds = new WeakMap();
/** {stretch: [a stretch of the station before, one of the station after]} of traffic.json odd_heavy. */
const oddOf = (doc) => {
  if (!odds.has(doc)) odds.set(doc, new Map((doc.odd_heavy || []).map(([k, a, b]) => [k, [a, b]])));
  return odds.get(doc);
};
const isOdd = (doc, k) => oddOf(doc).has(k);

/** The text of a stretch: "A-7 (Málaga, pk 961,1–966,7): 35.905 vehículos al día, 9 % pesados · estación secundaria
 * (12 días de aforo al año)"; a stretch of odd_heavy adds the shares of the stations on either side. Plain text (the
 * hex tooltip escapes it). */
export function segText(doc, k) {
  const s = doc.segments[k];
  const head = t("traffic.seg.head", { road: s[ROAD], prov: doc.provinces[s[PROV]], a: pk(s[PK_A]), b: pk(s[PK_B]) });
  if (s[IMD] == null) return `${head}: ${t("traffic.seg.none")}`;
  const n = t("traffic.seg", { count: int(s[IMD]), heavy: pct(share(s), 0) });
  const odd = oddOf(doc).get(k);
  const o = odd ? ` ${t("traffic.odd", { a: pct(share(doc.segments[odd[0]]), 0), b: pct(share(doc.segments[odd[1]]), 0) })}` : "";
  const st = s[STYPE] == null ? "" : ` · ${t(s[SRC] === 1 ? `traffic.station.nav.${s[STYPE]}` : `traffic.station.${s[STYPE]}`)}`;
  return `${head}: ${n}${o}${st}`;
}

/** A cell's stretches, busiest first in a lens (by that lens's value; uncounted last). */
function ranked(doc, cell, metric) {
  const ks = doc.cells[cell] || [];
  return [...ks].sort((a, b) => (value(doc, b, metric) ?? -1) - (value(doc, a, metric) ?? -1) || a - b);
}

export const TIP_SHOWN = 4;

const outs = new WeakMap();
const isOut = (doc, cell) => {
  if (!outs.has(doc)) outs.set(doc, new Set(doc.out_cells || []));
  return outs.get(doc).has(cell);
};

/** The lines a hex's tooltip adds: its stretches, busiest first, up to TIP_SHOWN and "y N tramos más"; a hex of the
 * provinces with no state roads says so, after the stretches of a neighbouring province that may cross it. */
export function cellTip(doc, cell, metric) {
  const ks = ranked(doc, cell, metric);
  const lines = ks.slice(0, TIP_SHOWN).map((k) => segText(doc, k));
  if (ks.length > TIP_SHOWN) lines.push(t("traffic.more", { n: ks.length - TIP_SHOWN }));
  if (isOut(doc, cell)) lines.push(doc.lenses[metric].out_label);
  return lines;
}

/** The lens arrays: values, and `tip(cell)` for the hex tooltip. */
export function lensLayer(doc, metric) {
  return { values: doc.lenses[metric].values, tip: (cell) => cellTip(doc, cell, metric) };
}

/** {cell: [link items]} for hit tests: item = {a, b, seg: {lens id: stretch}}. */
export const linkIndex = (doc) =>
  sharedIndex(doc.links.map(([a, b, st, sh]) => ({ a, b, seg: { road_traffic: st, road_trucks: sh } })));

/** The link item of `index` (linkIndex(doc)) within a few css px of (x, y) (world km), in a lens's widths. */
export const hitLink = (doc, index, grid, x, y, Rpx, metric) =>
  sharedHit(index, grid, x, y, Rpx, (it) => lineWidth(band(value(doc, it.seg[metric], metric), metric), Rpx));

/** The tooltip of a link (HTML; data escaped): the busiest stretch on it in the lens, as the hex tooltip says it. */
export const linkTip = (doc, it, metric) => esc(segText(doc, it.seg[metric]));

/** The cells a stretch marks. */
export const cellsOf = (doc, k) => doc.cells.flatMap((ks, c) => (ks?.includes(k) ? [c] : []));

/** The commerce advisor's roads: one row per road of the state network, its stretch with the most heavy vehicles, the
 * most first. Navarra's network and the stretches of odd_heavy stay out (DECISIONS E166). */
export function topHeavy(doc, n = 8) {
  const best = new Map();
  doc.segments.forEach((s, k) => {
    if (s[HEAVY] == null || s[SRC] !== 0 || isOdd(doc, k)) return;
    const b = best.get(s[ROAD]);
    if (!b || s[HEAVY] > doc.segments[b][HEAVY]) best.set(s[ROAD], k);
  });
  return [...best.values()].sort((a, b) => doc.segments[b][HEAVY] - doc.segments[a][HEAVY] || a - b).slice(0, n)
    .map((k) => {
      const s = doc.segments[k];
      return { seg: k, road: s[ROAD], prov: doc.provinces[s[PROV]], heavy: s[HEAVY], imd: s[IMD], share: share(s) };
    });
}

/** The state network's totals for the advisor, with the heavy share of its vehicle-km. */
export const totalsOf = (doc) => ({ ...doc.totals, heavyShare: doc.totals.heavy_veh_km / doc.totals.veh_km });

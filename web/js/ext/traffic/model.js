// The rules of the road traffic lenses that need no canvas (ext/traffic/index.js draws; tests/test_traffic_js.py runs
// this in node): width bands, the lens arrays, the tooltip texts and the commerce advisor's list. traffic.json is
// described in docs/DATA_CONTRACTS.md; a stretch is [road, province, pk_a, pk_b, km, class, imd, heavy, station code,
// station type, source] (source 0 the State's map, 1 Navarra's).
import { t } from "../../i18n.js";
import { esc, int, pct, trimmed } from "../../format.js";
import { linkIndex as sharedIndex, hitLink as sharedHit, zoomFactor } from "../layers/links.js";

const ROAD = 0, PROV = 1, PK_A = 2, PK_B = 3, IMD = 6, HEAVY = 7, STYPE = 9, SRC = 10;
// Per lens: the stretch column it reads, the column of traffic.json links it draws, and the upper ends of the first
// three width bands (DECISIONS E166: the total's are the Ministry's own legend, the heavy ones a convention).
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

/** The text of a stretch: "A-7 (Málaga, pk 966–968): 59.656 vehículos al día, 50 % pesados · estación de cobertura
 * (2 días de aforo al año)". Plain text (the hex tooltip escapes it). */
export function segText(doc, k) {
  const s = doc.segments[k];
  const head = t("traffic.seg.head", { road: s[ROAD], prov: doc.provinces[s[PROV]], a: pk(s[PK_A]), b: pk(s[PK_B]) });
  if (s[IMD] == null) return `${head}: ${t("traffic.seg.none")}`;
  const n = t("traffic.seg", { count: int(s[IMD]), heavy: pct(s[HEAVY] / s[IMD], 0) });
  const st = s[STYPE] == null ? "" : ` · ${t(s[SRC] === 1 ? `traffic.station.nav.${s[STYPE]}` : `traffic.station.${s[STYPE]}`)}`;
  return `${head}: ${n}${st}`;
}

/** A cell's stretches, busiest first in a lens (by that lens's value; uncounted last). */
function ranked(doc, cell, metric) {
  const ks = doc.cells[cell] || [];
  return [...ks].sort((a, b) => (value(doc, b, metric) ?? -1) - (value(doc, a, metric) ?? -1) || a - b);
}

export const TIP_SHOWN = 4;

/** The lines a hex's tooltip adds: its stretches, busiest first, up to TIP_SHOWN and "y N tramos más"; a hex of the
 * provinces with no state roads says so. */
export function cellTip(doc, cell, metric) {
  const ks = ranked(doc, cell, metric);
  if (!ks.length) return (doc.out_cells || []).includes(cell) ? [doc.lenses[metric].out_label] : [];
  const lines = ks.slice(0, TIP_SHOWN).map((k) => segText(doc, k));
  if (ks.length > TIP_SHOWN) lines.push(t("traffic.more", { n: ks.length - TIP_SHOWN }));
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

/** The commerce advisor's roads: one row per road, its stretch with the most heavy vehicles, the most first. */
export function topHeavy(doc, n = 8) {
  const best = new Map();
  doc.segments.forEach((s, k) => {
    if (s[HEAVY] == null) return;
    const b = best.get(s[ROAD]);
    if (!b || s[HEAVY] > doc.segments[b][HEAVY]) best.set(s[ROAD], k);
  });
  return [...best.values()].sort((a, b) => doc.segments[b][HEAVY] - doc.segments[a][HEAVY] || a - b).slice(0, n)
    .map((k) => {
      const s = doc.segments[k];
      return { seg: k, road: s[ROAD], prov: doc.provinces[s[PROV]], heavy: s[HEAVY], imd: s[IMD], share: s[HEAVY] / s[IMD] };
    });
}

/** The state network's totals for the advisor, with the heavy share of its vehicle-km. */
export const totalsOf = (doc) => ({ ...doc.totals, heavyShare: doc.totals.heavy_veh_km / doc.totals.veh_km });

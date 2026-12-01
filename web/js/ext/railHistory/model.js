// The rules of the railway network through time that need no canvas (ext/railHistory/index.js draws; tests/
// test_tren_historia_js.py runs this in node). tren_historia.json is described in docs/DATA_CONTRACTS.md.
//
// The one year rule (DECISIONS E266), here and nowhere else: a section or a station is open at the end of year Y when
// it opened in Y or before and either never closed, closed after Y, or reopened in Y or before. The km per year, the
// hex categories, the arrival year, the openings and closures of a year all derive from it.
import { t } from "../../i18n.js";
import { esc, fixed, int } from "../../format.js";

// Row indices of tren_historia.json (pipeline/build/spain_tren_historia.py).
const S_LINE = 0, S_SECTION = 1, S_CLASS = 2, S_OPEN = 3, S_CLOSE = 4, S_REOPEN = 5, S_KM10 = 6, S_LINKS = 7, S_CELLS = 8;
const T_NAME = 0, T_LINE = 1, T_X = 2, T_Y = 3, T_CELL = 4, T_CLASS = 5, T_OPEN = 6, T_CLOSE = 7, T_REOPEN = 8;

// index = class; a lower index wins a shared link (drawn on top). The file's `classes` must be these (pack checks).
export const CLASSES = ["hsr", "iberian", "narrow"];
// the categories of "La red de tren en {año}"; a hex outside the data (doc.outside), at sea or abroad is null
export const STATION = 0, TRACK = 1, LOST = 2, NONE = 3;
export const CATEGORIES = ["station", "track", "lost", "none"];

/** Open at the end of year y. */
export const openIn = (open, close, reopen, y) => open <= y && (close === 0 || close > y || (reopen !== 0 && reopen <= y));

/** The file's rows in typed arrays: P.S (sections) and P.T (stations); P.outside, the cells outside the data. */
export function pack(doc) {
  if (String(doc.classes) !== String(CLASSES)) throw new Error(`tren_historia.json classes ${doc.classes}, not ${CLASSES}`);
  const sec = doc.sections, st = doc.stations;
  const S = { n: sec.length, open: new Int16Array(sec.length), close: new Int16Array(sec.length), reopen: new Int16Array(sec.length),
              cls: new Uint8Array(sec.length), km: new Float64Array(sec.length), links: sec.map((r) => r[S_LINKS]),
              cells: sec.map((r) => r[S_CELLS]) };
  sec.forEach((r, k) => {
    S.open[k] = r[S_OPEN]; S.close[k] = r[S_CLOSE]; S.reopen[k] = r[S_REOPEN]; S.cls[k] = r[S_CLASS]; S.km[k] = r[S_KM10] / 10;
  });
  const T = { n: st.length, open: new Int16Array(st.length), close: new Int16Array(st.length), reopen: new Int16Array(st.length),
              cls: new Uint8Array(st.length), cell: new Int32Array(st.length), x: new Float64Array(st.length), y: new Float64Array(st.length) };
  st.forEach((r, k) => {
    T.open[k] = r[T_OPEN]; T.close[k] = r[T_CLOSE]; T.reopen[k] = r[T_REOPEN]; T.cls[k] = r[T_CLASS];
    T.cell[k] = r[T_CELL]; T.x[k] = r[T_X]; T.y[k] = r[T_Y];
  });
  return { doc, S, T, from: doc.span.from, to: doc.span.to, outside: new Set(doc.outside) };
}

export const sectionOpen = (P, k, y) => openIn(P.S.open[k], P.S.close[k], P.S.reopen[k], y);
export const stationOpen = (P, k, y) => openIn(P.T.open[k], P.T.close[k], P.T.reopen[k], y);

/** The sections open at the end of y (indices). */
export function sectionsAt(P, y) {
  const out = [];
  for (let k = 0; k < P.S.n; k++) if (sectionOpen(P, k, y)) out.push(k);
  return out;
}

/** The stations open at the end of y (indices). */
export function stationsAt(P, y) {
  const out = [];
  for (let k = 0; k < P.T.n; k++) if (stationOpen(P, k, y)) out.push(k);
  return out;
}

/** How many stations are open at the end of y: one per place, so a station the data records once per gauge
 * (Toledo and Toledo TAV, Ourense on Iberian and high speed) counts once. */
export function stationCount(P, y) {
  const seen = new Set();
  for (const k of stationsAt(P, y)) seen.add(`${P.T.x[k]},${P.T.y[k]}`);
  return seen.size;
}

/** The links of the network open at the end of y: [[a, b, class, section]], one per link, the class with the lowest
 * index (high speed over Iberian over narrow) and, within it, the longest section. */
export function linksAt(P, y) {
  const best = new Map();
  for (const k of sectionsAt(P, y)) {
    const L = P.S.links[k], c = P.S.cls[k];
    for (let i = 0; i < L.length; i += 2) {
      const key = L[i] * 1e6 + L[i + 1], had = best.get(key);
      if (!had || c < had[2] || (c === had[2] && P.S.km[k] > P.S.km[had[3]])) best.set(key, [L[i], L[i + 1], c, k]);
    }
  }
  return [...best.values()];
}

/** km open at the end of each year, by class: {years, km: [Float64Array per class], total: Float64Array}. */
export function kmSeries(P) {
  const n = P.to - P.from + 1, km = CLASSES.map(() => new Float64Array(n)), total = new Float64Array(n);
  for (let k = 0; k < P.S.n; k++) {
    for (let i = 0; i < n; i++) {
      if (!sectionOpen(P, k, P.from + i)) continue;
      km[P.S.cls[k]][i] += P.S.km[k];
      total[i] += P.S.km[k];
    }
  }
  return { years: Array.from({ length: n }, (_, i) => P.from + i), km, total };
}

/** The year's hex categories: values[c] = STATION, TRACK, LOST or NONE (land in the data with no rail by y), null at
 * sea, abroad and outside the data (`owner`: world.json's, < 0 off land); the open stations per cell for the tooltip
 * ({cell: [station]}); the last closure of a lost hex. */
export function hexState(P, y, owner) {
  const nCells = owner.length;
  const values = new Array(nCells).fill(null), open = new Map(), lostSince = new Map();
  const had = new Uint8Array(nCells), last = new Int16Array(nCells); // last: the latest closure ≤ y seen in the cell
  const shut = (o, c, r) => (r && r <= y ? 0 : c && c <= y ? c : 0); // the closure in force at the end of y, or 0
  P.S.cells.forEach((cells, k) => {
    if (P.S.open[k] > y) return;
    const on = sectionOpen(P, k, y), c = shut(P.S.open[k], P.S.close[k], P.S.reopen[k]);
    for (const cell of cells) {
      had[cell] = 1;
      if (on && values[cell] !== STATION) values[cell] = TRACK;
      if (c > last[cell]) last[cell] = c;
    }
  });
  for (let k = 0; k < P.T.n; k++) {
    if (P.T.open[k] > y) continue;
    const cell = P.T.cell[k];
    had[cell] = 1;
    if (stationOpen(P, k, y)) {
      values[cell] = STATION;
      if (!open.has(cell)) open.set(cell, []);
      open.get(cell).push(k);
    } else {
      const c = shut(P.T.open[k], P.T.close[k], P.T.reopen[k]);
      if (c > last[cell]) last[cell] = c;
    }
  }
  const counts = CATEGORIES.map(() => 0);
  for (let c = 0; c < nCells; c++) {
    if (had[c] && values[c] == null) {
      values[c] = LOST;
      lostSince.set(c, last[c]);
    }
    if (values[c] == null && owner[c] >= 0 && !P.outside.has(c)) values[c] = NONE;
    if (values[c] != null) counts[values[c]]++;
  }
  return { values, open, lostSince, counts };
}

/** The year the first station of each hex opened (values), that station (first[c]) and, when every station of the
 * hex has closed for good by the end of the data, the year the last one closed (gone[c]). */
export function arrival(P, nCells) {
  const values = new Array(nCells).fill(null), first = new Array(nCells).fill(-1), gone = new Array(nCells).fill(null);
  const alive = new Uint8Array(nCells), lastClose = new Int16Array(nCells);
  for (let k = 0; k < P.T.n; k++) {
    const c = P.T.cell[k];
    if (values[c] == null || P.T.open[k] < values[c]) { values[c] = P.T.open[k]; first[c] = k; }
    if (stationOpen(P, k, P.to)) alive[c] = 1;
    else lastClose[c] = Math.max(lastClose[c], P.T.close[k]);
  }
  for (let c = 0; c < nCells; c++) if (values[c] != null && !alive[c]) gone[c] = lastClose[c];
  return { values, first, gone };
}

/** What opens (or reopens) in y and what closes in y, longest first: [{ks: [section], km}]. The rows of one line and
 * section and gauge that open together are one item (the data splits Barcelona-Mataró in three because its parts closed in
 * different years); a closure keeps its rows apart, since there the split means something. An item under 0.05 km
 * (a stub, doc.left_out.sections_stub) is left out of both lists. */
export function changesIn(P, y) {
  const opened = new Map(), closed = [];
  for (let k = 0; k < P.S.n; k++) {
    if (P.S.open[k] === y || P.S.reopen[k] === y) {
      const r = P.doc.sections[k], key = `${r[S_CLASS]}|${r[S_LINE]}|${JSON.stringify(r[S_SECTION])}`;
      if (!opened.has(key)) opened.set(key, { ks: [], km: 0 });
      const it = opened.get(key);
      it.ks.push(k);
      it.km += P.S.km[k];
    }
    if (P.S.close[k] === y) closed.push({ ks: [k], km: P.S.km[k] });
  }
  const shown = (list) => list.filter((it) => it.km >= 0.05).sort((a, b) => b.km - a.km || a.ks[0] - b.ks[0]);
  return { opened: shown([...opened.values()]), closed: shown(closed) };
}

/** Sum of the km of a list of items. */
export const kmOf = (items) => items.reduce((s, it) => s + it.km, 0);

/** The cells of a section (for flyToCells): never empty (pipeline/build/spain_tren_historia.hexes_of). */
export const sectionCells = (P, k) => P.S.cells[k];

// --- years ------------------------------------------------------------------------------------------------------
/** A year as the URL writes it (four digits), or null. */
export const yearOf = (v) => (/^\d{4}$/.test(String(v ?? "")) ? +v : null);
/** A year from the URL within the span, or null. */
export function parseYear(v, P) {
  const y = yearOf(v);
  return y != null && y >= P.from && y <= P.to ? y : null;
}
/** One step forward: a year, or to the next round decade. */
export const next = (y, step, lo, hi) => Math.min(hi, step === 1 ? y + 1 : Math.floor(y / step) * step + step);
/** One step back: a year, or to the previous round decade (the first year at most). */
export const prev = (y, step, lo, hi) => Math.max(lo, step === 1 ? y - 1 : Math.ceil(y / step) * step - step);

// --- words ------------------------------------------------------------------------------------------------------
export const className = (c) => t(`railHistory.class.${CLASSES[c]}`);
export const lineName = (doc, idx) => (idx == null ? null : doc.lines[idx]);

/** "Línea Tudela-Bilbao, tramo Haro-Castejon" without the parts the data leaves blank. */
export function sectionLabel(P, k) {
  const r = P.doc.sections[k], line = lineName(P.doc, r[S_LINE]), section = r[S_SECTION];
  if (line && section && section !== line) return t("railHistory.tip.lineSection", { line, section });
  if (line || section) return t("railHistory.tip.line", { line: line || section });
  return t("railHistory.tip.unnamed");
}

/** "Barcelona-Mataró · Barcelona-Mataró" for the panel's lists. */
export function sectionShort(P, k) {
  const r = P.doc.sections[k], line = lineName(P.doc, r[S_LINE]), section = r[S_SECTION];
  const parts = [line, section && section !== line ? section : null].filter(Boolean);
  return parts.length ? parts.join(" · ") : t("railHistory.tip.unnamed");
}

/** A correction of the data, as the panel lists it: "Sanabria-A Gudiña: apertura en 2021, no en 2015". */
export const correctionText = (c) => t(`railHistory.correction.${c.field}`, { label: c.name, from: c.from, to: c.to });

/** km as the panel writes it: one decimal under 10 km, "menos de 0,1 km" for a stub. */
export const kmText = (km) => (km < 0.05 ? t("railHistory.kmTiny") : t("railHistory.km", { km: km < 10 ? fixed(km, 1) : int(km) }));

const years = (o, c, r, opened, closed, reopened) => [t(opened, { year: o }), c ? t(closed, { year: c }) : null,
  r ? t(reopened, { year: r }) : null].filter(Boolean).join(" · ");

/** The tooltip of a stretch of track (HTML; data escaped). */
export function linkTip(P, k) {
  return `${esc(sectionLabel(P, k))} · ${esc(className(P.S.cls[k]))} · ${esc(years(P.S.open[k], P.S.close[k], P.S.reopen[k],
    "railHistory.tip.opened", "railHistory.tip.closed", "railHistory.tip.reopened"))}`;
}

/** The tooltip of a station (HTML; data escaped). */
export function stationTip(P, k) {
  const r = P.doc.stations[k], line = lineName(P.doc, r[T_LINE]);
  return [`<b>${esc(r[T_NAME])}</b>`, esc(t("railHistory.tip.station")), line ? esc(t("railHistory.tip.stationLine", { line })) : null,
    esc(years(P.T.open[k], P.T.close[k], P.T.reopen[k], "railHistory.tip.stOpened", "railHistory.tip.stClosed", "railHistory.tip.stReopened"))]
    .filter(Boolean).join(" · ");
}

/** The lens's own tooltip lines for a hex in year y (plain text). */
export function hexTip(P, state, cell) {
  const v = state.values[cell];
  if (v === STATION) {
    const names = state.open.get(cell).map((k) => P.doc.stations[k][T_NAME]);
    const shown = names.slice(0, 3).join(", ");
    return names.length > 3 ? t("railHistory.hex.stationsMore", { names: shown, n: names.length - 3 }) : t("railHistory.hex.stations", { names: shown });
  }
  if (v === LOST && state.lostSince.get(cell)) return t("railHistory.hex.lostSince", { year: state.lostSince.get(cell) });
  return null;
}

/** The arrival lens's tooltip lines for a hex (plain text). */
export function arrivalTip(P, arr, cell) {
  const k = arr.first[cell];
  if (k < 0) return null;
  const r = P.doc.stations[k], line = lineName(P.doc, r[T_LINE]);
  const out = [line ? t("railHistory.arrival.firstLine", { name: r[T_NAME], line, year: r[T_OPEN] })
    : t("railHistory.arrival.first", { name: r[T_NAME], year: r[T_OPEN] })];
  if (arr.gone[cell]) out.push(t("railHistory.arrival.gone", { year: arr.gone[cell] }));
  return out;
}

// --- drawing sizes -------------------------------------------------------------------------------------------------
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
/** Track width in css px by class (high speed widest). */
export const lineWidth = (c, Rpx) => [2.2, 1.5, 1][c] * clamp(Rpx / 8, 0.7, 2);
/** A station's dot radius in css px. */
export const dotRadius = (Rpx) => clamp(Rpx * 0.12, 1.1, 3.2);

/** The open station whose dot holds (x, y) (world km), or null. `list`: station indices drawn, last on top. */
export function hitStation(P, list, x, y, Rpx, R) {
  const s = Rpx / R, r = (dotRadius(Rpx) + 2) / s;
  for (let i = list.length - 1; i >= 0; i--) {
    const k = list[i];
    if ((P.T.x[k] - x) ** 2 + (P.T.y[k] - y) ** 2 <= r * r) return k;
  }
  return null;
}

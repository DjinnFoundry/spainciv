// The rules of the train lens that need no canvas (ext/transit/index.js draws; tests/test_transit_js.py runs this in
// node): link bands, station sizes, hit tests and the tooltip texts. transit.json is described in docs/DATA_CONTRACTS.md.
import { t } from "../../i18n.js";
import { clock, dayMonth, esc, int } from "../../format.js";
import { country } from "../../app/country.js";
import { formatDuration } from "../../ui/lenses.js";
import { linkIndex as sharedIndex, hitLink as sharedHit, zoomFactor } from "../layers/links.js";

// Passenger trains a day on a link: 1–9, 10–49, 50 or more (DECISIONS E101).
export const BANDS = [10, 50];
export const band = (n) => (n >= BANDS[1] ? 2 : n >= BANDS[0] ? 1 : 0);
export const GHOST = "g";

/** transit.json links → [[a, b, band]] for the line pieces, and ghost links → [[a, b, "g"]]. */
export function lineClasses(doc) {
  return {
    served: (doc.links || []).map(([a, b, n]) => [a, b, band(n)]),
    ghost: (doc.ghost || []).map(([a, b]) => [a, b, GHOST]),
  };
}

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
/** Served line width in css px by band. */
export const lineWidth = (b, Rpx) => [1, 1.8, 2.8][b] * zoomFactor(Rpx);
/** A station's dot radius in css px: the area follows its trains of the day. */
export const stationRadius = (trains, Rpx) => clamp(0.7 + 0.11 * Math.sqrt(trains), 1, 5) * zoomFactor(Rpx);
export const totalTrains = (st) => st.trains.reduce((p, q) => p + q, 0);

/** "9 de diciembre" / "9 December": the day of the timetable without the year. */
export function dayLabel(iso, locale = country().locale) {
  const [, m, d] = iso.split("-").map(Number);
  return dayMonth(m, d, locale);
}

/** The lens arrays from transit.json: values (minutes), and each hex's station as a label ("desde Sevilla-Santa Justa"). */
export function lensLayer(doc) {
  const names = doc.stations.map((s) => t("transit.hex.from", { name: s.name }));
  const labels = doc.lens.station.map((k) => (k == null ? undefined : [k]));
  return { values: doc.lens.values, names, labels };
}

/** The legs of a journey: [train label, from, to], a walk's label null ("a pie a València-Joaquín Sorolla"). */
export function legs(list) {
  const leg = ([label, from, to]) => (label == null ? t("transit.station.walk", { to: esc(to) }) : esc(`${label} ${from} → ${to}`));
  if (list.length === 1 && list[0][0] != null) return esc(list[0][0]);
  return list.map(leg).join("; ");
}

/** "(14 de alta velocidad y larga distancia y 133 de Cercanías)": the kinds of train a station has, zeros left out. */
function split(trains, locale = country().locale) {
  const parts = ["ld", "md", "cer"].map((k, i) => (trains[i] ? t(`transit.station.kind.${k}`, { n: int(trains[i]) }) : null)).filter(Boolean);
  return parts.length ? t("transit.station.split", { kinds: new Intl.ListFormat(locale, { type: "conjunction" }).format(parts) }) : "";
}

/** A time of the service day in minutes with its preposition: "a las 23:27", "a la 01:03 de la madrugada", "a
 *  medianoche" / "at 23:27", "at 01:03, after midnight", "at midnight". The last train of a day can leave after
 *  midnight (minutes from 1440 on; DECISIONS E544). */
export function atTime(min) {
  if (min === 1440) return t("transit.at.midnight");
  const time = min > 1440 ? t("transit.station.night", { time: clock(min) }) : clock(min);
  return t(Math.floor(min / 60) % 24 === 1 ? "transit.at.one" : "transit.at", { time });
}

/** The first and last train of a station (primer_ultimo.json's [first, last] minutes), in one line: "Su único tren
 *  sale a las 07:26." with one train, "Todos sus trenes salen a las 20:03." with more at one time. */
export function spanText(span, trains) {
  const [first, last] = span;
  if (first === last) return t(trains === 1 ? "transit.station.only" : "transit.station.same", { at: atTime(first) });
  return `${t("transit.station.first", { at: atTime(first) })} ${t("transit.station.last", { at: atTime(last) })}`;
}

/** primer_ultimo.json's spans onto transit.json's stations (`st.span`, read when a tooltip opens); false when the file
 *  is missing or is not one span per station. */
export function attachSpans(d, pu) {
  if (!pu?.stations || pu.stations.length !== d.stations.length) return false;
  d.stations.forEach((st, k) => { st.span = pu.stations[k]; });
  return true;
}

/** The lens note with primer_ultimo.json's rule for the first and last train after it. */
export const spanNote = (note, pu) => [note, pu.rules?.span].filter(Boolean).join(" ");

/** The tooltip of a station (HTML; data escaped). With `st.span` (primer_ultimo.json), its first and last train. */
export function stationTip(st, date) {
  const n = totalTrains(st);
  const lines = [`<b>${esc(st.name)}</b>: ${t("transit.station.trains", { n, count: int(n), date })}${n ? ` ${split(st.trains)}` : "."}`];
  if (st.span) lines.push(spanText(st.span, n));
  const b = st.best;
  if (st.madrid) lines.push(t("transit.station.madrid"));
  else if (!b) lines.push(t("transit.station.none"));
  else {
    const changes = b.changes ? t("transit.station.changes", { n: b.changes }) : t("transit.station.direct");
    lines.push(t("transit.station.best", { time: formatDuration(b.min), dep: b.dep, arr: b.arr, to: esc(b.to), changes, legs: legs(b.legs) }));
  }
  return lines.join("<br>");
}

/** The tooltip of a stretch of track. */
export const linkTip = (it, date) =>
  it.kind === "ghost" ? t("transit.link.ghost", { date }) : t("transit.link.served", { n: it.n, count: int(it.n), date });

/** The station whose dot holds (x, y) (world km), the smallest on top (drawn last), or null. */
export function hitStation(list, x, y, Rpx, R) {
  const s = Rpx / R;
  for (let k = list.length - 1; k >= 0; k--) {
    const st = list[k];
    const r = (stationRadius(totalTrains(st), Rpx) + 2) / s;
    if ((st.x - x) ** 2 + (st.y - y) ** 2 <= r * r) return st;
  }
  return null;
}

/** {cell: [link items]} for hit tests: item = {kind: "served" | "ghost", a, b, n}. */
export const linkIndex = (doc) => sharedIndex([...(doc.links || []).map(([a, b, n]) => ({ kind: "served", a, b, n })),
                                              ...(doc.ghost || []).map(([a, b]) => ({ kind: "ghost", a, b, n: 0 }))]);

/** The link within a few css px of (x, y) (world km), the nearest; links of the pointer's hex and its neighbours. */
export const hitLink = (index, grid, x, y, Rpx) =>
  sharedHit(index, grid, x, y, Rpx, (it) => (it.kind === "ghost" ? 1 : lineWidth(band(it.n), Rpx)));

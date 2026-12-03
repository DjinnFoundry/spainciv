// Ida y vuelta en el día without the DOM (ext/rutas/index.js puts it under the train row of «De A a B»;
// tests/test_ida_vuelta_js.py runs this in node). ida_vuelta.json (pipeline/build/spain_primer_ultimo.py,
// docs/DATA_CONTRACTS.md) holds the first journey out and the last one back of every case the train row covers
// (E414); the stay and the verdict are worked out here (DECISIONS E545, E546). Times are minutes of the service day.
import { t } from "../../i18n.js";
import { formatDuration } from "../../ui/lenses.js";
import { atTime } from "../transit/model.js";
import { trainFor } from "./model.js";

export const FILE = "ida_vuelta";

/** The file with its area index (an INE code → its row), or null for a file that is not one. */
export function decode(doc) {
  if (!doc?.madrid || !doc.areas || !doc.first) return null;
  return { doc, n: doc.areas.length, area: new Map(doc.areas.map((id, k) => [id, k])) };
}

/**
 * The day trip from hex A to hex B and back, where trainFor (tren_coche.json, `td`) gives a train figure:
 *   to Madrid, from the station of the train row (to_station[A]); from Madrid, to it (from_station[B]); between two
 *   urban areas, between the stations of the two municipalities.
 * → {kind, verdict: "yes" | "short" | "tight" | "negative" | "noBack" | "noOut", out: [dep, arr] | null,
 *    back: [dep, arr] | null, stayMin: back's departure − out's arrival | null}, or null without the file or a train
 *    figure. "tight": the way back leaves less than the lens's minutes to change trains (params.change_min) after the
 *    way out arrives, maybe on the same train as it goes on; "short": under params.min_stay_min.
 */
export function dayTrip(td, dv, cellA, cellB) {
  if (!td || !dv) return null;
  const tr = trainFor(td, cellA, cellB);
  if (tr.none) return null;
  const d = td.doc, m = dv.doc.madrid;
  let out, back;
  if (tr.kind === "to") {
    const k = d.to_station[cellA];
    [out, back] = [m.to_first[k], m.from_last[k]];
  } else if (tr.kind === "from") {
    const k = d.from_station[cellB];
    [out, back] = [m.from_first[k], m.to_last[k]];
  } else {
    const a = dv.area.get(d.areas[td.areaByCell.get(cellA)].id), b = dv.area.get(d.areas[td.areaByCell.get(cellB)].id);
    if (a == null || b == null) return null;
    [out, back] = [dv.doc.first[a * dv.n + b], dv.doc.last[b * dv.n + a]];
  }
  out ??= null;
  back ??= null;
  const stayMin = out && back ? back[0] - out[1] : null;
  const p = dv.doc.params;
  const verdict = !out ? "noOut" : !back ? "noBack" : stayMin < 0 ? "negative" : stayMin < p.change_min ? "tight"
    : stayMin < p.min_stay_min ? "short" : "yes";
  return { kind: tr.kind, verdict, out, back, stayMin };
}

/** The verdict in one sentence, with no figure (A128, A129). */
export function verdictText(r) {
  if (r.verdict === "noOut") return t(r.kind === "pair" ? "idaVuelta.verdict.noOut.pair" : "idaVuelta.verdict.noOut");
  return t(`idaVuelta.verdict.${["short", "tight", "negative"].includes(r.verdict) ? "no" : r.verdict}`);
}

/** A stay as the sentence says it, one rounded figure: exact under 5 minutes, to 5 minutes under an hour, to the half
 *  hour from an hour up, with "casi" / "almost" or "más de" / "over" when the rounding moved it, as approx.js words a
 *  figure ("casi 2 h", "más de 12 h", "casi 3 h y media"). */
export function roughStay(min) {
  let r, time;
  if (min < 60) {
    r = min < 5 ? min : Math.round(min / 5) * 5;
    time = formatDuration(r);
  } else {
    const halves = Math.round(min / 30), h = Math.floor(halves / 2);
    r = halves * 30;
    time = halves % 2 ? t("idaVuelta.time.half", { h }) : formatDuration(h * 60);
  }
  return r === min ? time : t(r > min ? "idaVuelta.almost" : "idaVuelta.over", { time });
}

/** The sentence with the time there, or "" for a verdict that has none (no train out or back). */
export function stayText(dv, r) {
  if (r.verdict === "negative") return t("idaVuelta.stay.negative");
  if (r.verdict === "tight") return t("idaVuelta.stay.tight", { change: dv.doc.params.change_min });
  if (r.verdict === "short" || r.verdict === "yes") return t(`idaVuelta.stay.${r.verdict}`, { time: roughStay(r.stayMin) });
  return "";
}

/** The exact times for the «Cifras exactas» fold (plain text), said as the day trip's so they read apart from the train
 *  row's: the journey out, the one back, and the time there when there is one (not with a way back that leaves before
 *  the way out arrives or too soon after to change trains). */
export function exactLines(r) {
  const at = ([dep, arr]) => ({ dep: atTime(dep), arr: atTime(arr) });
  const lines = [];
  if (r.out) lines.push(t("idaVuelta.exact.out", at(r.out)));
  if (r.back) lines.push(t("idaVuelta.exact.back", at(r.back)));
  if (r.verdict === "short" || r.verdict === "yes") lines.push(t("idaVuelta.exact.stay", { time: formatDuration(r.stayMin) }));
  return lines;
}

/** The file's rules for the fold, after the train row's. */
export const ruleLines = (dv) => [dv.doc.rules.day, dv.doc.rules.stay];

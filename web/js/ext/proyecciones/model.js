// The rules of the projections lenses (web/js/ext/proyecciones/index.js), on proyecciones.json
// (pipeline/build/spain_proyecciones.py): provinces in world.json's `states` order, so province k is the hexes whose
// owner is k, with one value a year in `years`.
import { t } from "../../i18n.js";
import { int, pct, signedPct } from "../../format.js";

const STEP = 0.005; // a fixed domain is rounded outward to half a percent

/** The year a URL value names, kept within `years` (first … last); null when it is not a whole year. */
export function parseHorizon(v, years) {
  if (v == null || !years?.length) return null;
  const s = String(v);
  if (!/^\d{1,4}$/.test(s)) return null;
  return Math.min(years[years.length - 1], Math.max(years[0], Number(s)));
}

/** A place's change in population from the first year to year index yi (0 in the first year). */
export const change = (p, yi) => p.total[yi] / p.total[0] - 1;

/** A place's value of a measure in year index yi: the change since the first year, or the share aged 65+. */
export const measureOf = (p, yi, measure) => (measure === "change" ? change(p, yi) : p.old65[yi]);

/** Each hex's value: its province's (owner index), null off the land. */
export function hexValues(owner, provinces, yi, measure) {
  const byProvince = provinces.map((p) => measureOf(p, yi, measure));
  return Array.from(owner, (o) => (o >= 0 && o < byProvince.length ? byProvince[o] : null));
}

const down = (x) => Math.floor(x / STEP + 1e-9) * STEP;
const up = (x) => Math.ceil(x / STEP - 1e-9) * STEP;
const round = (x) => Math.round(x * 1e6) / 1e6;

/** The colour domain of a measure, the same in every year: ±the largest change of any province in any year
 *  (symmetric, so no change sits in the middle of the diverging ramp), or [lowest, highest] share aged 65+. */
export function fixedDomain(doc, measure) {
  const [lo, hi] = range(doc, measure);
  if (measure === "change") {
    const m = up(Math.max(-lo, hi));
    return [round(-m), round(m)];
  }
  return [round(down(lo)), round(up(hi))];
}

/** [lowest, highest] value of a measure over every province and year. */
export function range(doc, measure) {
  const all = doc.provinces.flatMap((p) => doc.years.map((_, yi) => measureOf(p, yi, measure)));
  return [Math.min(...all), Math.max(...all)];
}

/** The `n` provinces highest and the `n` lowest on a measure in year index yi, as province indices; ties go by name.
 *  For "change", the ones that grow most and shrink most (that grow least, when fewer than n shrink), and `shrinking`
 *  counts the provinces that lose people; for "old65", the highest and lowest shares aged 65+. */
export function ranking(doc, yi, n, names, measure = "change") {
  const ks = doc.provinces.map((_, k) => k);
  const v = (k) => measureOf(doc.provinces[k], yi, measure);
  const by = (sign) => (a, b) => sign * (v(b) - v(a)) || names[a].localeCompare(names[b]);
  const grow = [...ks].sort(by(1)).slice(0, n);
  const shrink = [...ks].sort(by(-1)).slice(0, n);
  return { grow, shrink, shrinking: ks.filter((k) => change(doc.provinces[k], yi) < 0).length };
}

/** A signed whole number: "+8.738", "−7.390". */
export const signedInt = (n) => `${n < 0 ? "−" : "+"}${int(Math.abs(n))}`;

/** What a place (province index k, or "nation") has in year index yi, for a measure: the tooltip's text after the
 *  name, and the dock's line of the province picked on the map. */
export function tipBody(doc, k, yi, measure) {
  const p = k === "nation" ? doc.nation : doc.provinces[k];
  const y0 = doc.years[0], y = doc.years[yi];
  if (measure === "old65") {
    return yi === 0 ? t("proy.tip.oldBase", { share: pct(p.old65[0], 1), from: y0 })
      : t("proy.tip.old", { from: y0, to: y, a: pct(p.old65[0], 1), b: pct(p.old65[yi], 1) });
  }
  return yi === 0 ? t("proy.tip.popBase", { pop: int(p.total[0]), from: y0 })
    : t("proy.tip.pop", { a: int(p.total[0]), b: int(p.total[yi]), from: y0, to: y, change: signedPct(change(p, yi), 1),
      spain: signedInt(p.spain_born[yi] - p.spain_born[0]), abroad: signedInt(p.abroad[yi] - p.abroad[0]) });
}

/** The tooltip line of a place in year index yi, for a measure: its name, tipBody() and the caveat. */
export const tipLine = (doc, k, yi, measure, name) => t("proy.tip", { name, body: tipBody(doc, k, yi, measure) });

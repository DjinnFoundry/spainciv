// The rules of «¿Aguanta tu casa?», without the DOM (ext/sismo/index.js draws them; tests/test_sismo_js.py runs them
// in node): the lens values and the houses lens's domain, the share of main dwellings built before a cut, the median
// band, the panel's sentences (one rounded figure each, approx.js, DECISIONS A129) and the earthquakes' order. sismo.json
// (pipeline/build/spain_sismo.py) holds the figures; nothing here mixes the ground with the houses (A273): no sentence
// names both, and nothing is ordered by both.
import { t } from "../../i18n.js";
import { approxPct, num } from "../../approx.js";

// Two single-hue ramps, checked with the dataviz validator (ordinal: monotone lightness, step gaps, the light end
// clearing the sea #0d2a47 and the dark panel #14121a): jade for the ground, brick for the houses. Neither hue is
// used by the wildfire lens (purple to amber) or the home ownership lens (olive).
export const GROUND_RAMP = ["#2a7060", "#348571", "#3f9b84", "#4cb197", "#5dc7ab", "#78dcc2"];
export const HOUSES_RAMP = ["#8a432c", "#a2533a", "#b96549", "#cd795a", "#df8f6e", "#eea888"];
export const MILLI = 1000;
const FIT = 0.02; // the houses lens's domain leaves out this share of hexes at each end

/** Each hex's PGA in g (sismo.json keeps thousandths), null off land. */
export const pgaValues = (doc) => doc.pga.map((v) => (v == null ? null : v / MILLI));

/** The bands built before `cut` (a band's first year). */
const before = (doc, cut) => doc.bands.map((b) => b.to < cut);

/** The share of a unit's main dwellings of known year built before `cut`; null without any. */
export function share(doc, unit, cut) {
  const total = unit.principal.reduce((s, v) => s + v, 0);
  if (!total) return null;
  const keep = before(doc, cut);
  return unit.principal.reduce((s, v, k) => s + (keep[k] ? v : 0), 0) / total;
}

/** Each hex's share before `cut` (its unit's), null off land. A fresh array: a cut change replaces the lens values. */
export function hexValues(doc, cut) {
  const shares = doc.units.map((u) => share(doc, u, cut));
  return doc.unit_of.map((k) => (k == null ? null : shares[k]));
}

/** The houses lens's domain for some hex values: from the FIT quantile to the 1 − FIT one, to whole percents, so the
 *  colours spread over the hexes at every cut (E573). [0, 1] without values. */
export function fitDomain(values) {
  const v = values.filter((x) => x != null).sort((a, b) => a - b);
  if (!v.length) return [0, 1];
  const at = (q) => v[Math.round(q * (v.length - 1))];
  const lo = Math.floor(at(FIT) * 100) / 100, hi = Math.ceil(at(1 - FIT) * 100) / 100;
  return hi > lo ? [lo, hi] : [Math.max(0, lo - 0.01), Math.min(1, lo + 0.01)];
}

/** The band (index into doc.bands) of a unit's middle dwelling once its dwellings of known year are ordered by age:
 *  the first band at which those built so far reach half. Its next band's first year is spain_sismo.default_cut's
 *  rule. */
export function medianBand(doc, unit) {
  const total = unit.principal.reduce((s, v) => s + v, 0);
  let acc = 0;
  for (let k = 0; k < unit.principal.length - 1; k++) {
    acc += unit.principal[k];
    if (2 * acc >= total) return k;
  }
  return unit.principal.length - 1;
}

/** A cut from a link: one of the file's cuts, else null. */
export function parseCut(v, doc) {
  const n = /^\d{4}$/.test(v ?? "") ? +v : null;
  return doc.cuts.includes(n) ? n : null;
}

/** The hash value of a cut: null for the file's default. */
export const hashOf = (doc, cut) => (cut === doc.default_cut ? null : String(cut));

/** A PGA in g as the panel's sentence says it: two decimals at most ("0,19", "0,05"), one significant digit below
 *  0,01 g. The thousandths are in the fold. */
export function roundG(x) {
  if (!(x > 0)) return 0;
  if (x >= 0.01) return Math.round(x * 100) / 100;
  const step = 10 ** Math.floor(Math.log10(x));
  return +(Math.round(x / step) * step).toFixed(-Math.floor(Math.log10(step)));
}

/** A rounded PGA written in `lang`: "0,2", "0,015". */
export function gText(x, lang) {
  const v = roundG(x), d = Math.max(0, (String(v).split(".")[1] ?? "").length);
  return num(v, d, lang);
}

/** The ground's sentence for a hex (one rounded figure): «El IGN calcula aquí una aceleración del suelo de unos
 *  0,2 g.»; null without a PGA. */
export function groundLine(doc, cell, lang) {
  const v = doc.pga[cell];
  if (v == null) return null;
  return t("sismo.site.ground", { g: gText(v / MILLI, lang) });
}

/** The houses' sentence for a unit (one figure): at the default cut, the band of its middle dwelling by age; at
 *  another cut, the rounded share before it. null for a unit without dwellings of known year. */
export function housesLine(doc, unit, cut, lang) {
  const s = share(doc, unit, cut);
  if (s == null) return null;
  if (cut === doc.default_cut) {
    const b = doc.bands[medianBand(doc, unit)];
    return b.from == null ? t("sismo.site.medianBefore", { name: unit.name, year: b.to + 1 })
      : t("sismo.site.median", { name: unit.name, a: b.from, b: b.to });
  }
  return t("sismo.site.share", { name: unit.name, pct: approxPct(s, lang), year: cut });
}

/** Spain's sentence for a cut: «En España, cerca del 50 % de las viviendas principales se construyó antes de 1981.» */
export const spainLine = (doc, cut, lang) => t("sismo.spain", { pct: approxPct(share(doc, doc.spain, cut), lang), year: cut });

/** The earthquakes by intensity, highest first, then by date. */
export const byIntensity = (quakes) => [...quakes].sort((a, b) => b.int_n - a.int_n || a.date.localeCompare(b.date));

/** The earthquakes of a hex, by date. */
export const quakesIn = (doc, cell) => doc.quakes.filter((q) => q.cell === cell);

/** The tooltip's line of a hex's earthquakes: «1674 (VIII), 2011 (VII)»; null without any. */
export function quakeTip(doc, cell) {
  const qs = quakesIn(doc, cell);
  return qs.length ? qs.map((q) => `${q.date.slice(0, 4)} (${q.int})`).join(", ") : null;
}

/** [[cell, weight]] of the hexes with an earthquake: the weight grows with the strongest one (2 at VII, 16 at X), so a
 *  dot's radius (min + per × log2(weight)) steps by intensity. */
export function dotCells(doc) {
  const top = new Map();
  for (const q of doc.quakes) top.set(q.cell, Math.max(top.get(q.cell) ?? 0, q.int_n));
  return [...top].map(([c, i]) => [c, 2 ** (i - doc.min_intensity + 1)]);
}

/** A unit's bars: [{id, name, share, spain, before}] of each band over its dwellings of known year, Spain's beside
 *  them, `before` for a band built before `cut`. */
export function bars(doc, unit, cut) {
  const sum = (u) => u.principal.reduce((s, v) => s + v, 0);
  const a = sum(unit), b = sum(doc.spain);
  return doc.bands.map((band, k) => ({ id: band.id, name: band.name, share: a ? unit.principal[k] / a : 0,
    spain: doc.spain.principal[k] / b, before: band.to < cut }));
}

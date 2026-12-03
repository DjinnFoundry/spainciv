// The pantry's rules, without the DOM (ext/despensa/index.js and the prosperity advisor's section
// advisors/views/prosperityPantry.js draw them; tests/test_despensa_js.py runs them in node): which food a link names,
// the per-hex values of a food, the lens object that shows it, a community's tooltip figures and the communities in
// order. despensa.json comes from pipeline/build/spain_despensa.py: each food has Spain's series (`spain`) and each
// community's (`values`, code → one figure a year of `years`), and `community_of` maps a province to its community.

export const DIGITS = 1; // decimals the lens shows (spain_despensa.DIGITS)

const last = (series) => series[series.length - 1];
const round = (x, d = DIGITS) => Math.round(x * 10 ** d) / 10 ** d;

/** The food of `id`, or null. */
export const foodOf = (doc, id) => doc?.foods?.find((f) => f.id === id) ?? null;

/** The food a link names (#alimento=sidra): its id, or the file's default for anything else. */
export function parseFood(value, doc) {
  return typeof value === "string" && foodOf(doc, value) ? value : doc.default;
}

/** Each hex's figure for `food` in the latest year: its province's community's (owner → states[o].fips →
 *  community_of), null off the land and where the panel has no figure (Ceuta, Melilla). A fresh array. */
export function cellValues(doc, food, owner, states) {
  const byState = states.map((s) => {
    const series = food.values[doc.community_of[s.fips ?? s]];
    return series ? last(series) : null;
  });
  return Array.from(owner, (o) => (o >= 0 ? byState[o] : null));
}

/** The lens `base` (the lenses.json lens, or a copy of it) showing `food`: its values, unit, colour domain and
 *  Spain's figure, with `heading` as given. A new object; `base` is not touched. */
export function foodLens(base, doc, food, { owner, states, heading }) {
  return { ...base, values: cellValues(doc, food, owner, states), unit: food.unit_text, heading,
    decimals: decimalsOf(food), domain: food.domain, national: round(last(food.spain), decimalsOf(food)), national_basis: "source" };
}

/** What a hex's tooltip line says of community `code`: {value (latest), series (every year), spain (latest),
 *  first, last (years)}; null for a community the panel does not cover. */
export function tipLine(doc, food, code) {
  const series = food.values[code];
  if (!series) return null;
  return { value: last(series), series: [...series], spain: last(food.spain), first: doc.years[0], last: last(doc.years) };
}

/** The communities by the food's latest figure, highest first (ties by code): [{code, value}]. */
export function ranked(doc, food) {
  return doc.communities.map((code) => ({ code, value: last(food.values[code]) }))
    .sort((a, b) => b.value - a.value || a.code.localeCompare(b.code));
}

/** The provinces of a community, as indices into `states` (world.json's). */
export function statesOf(doc, code, states) {
  const out = [];
  states.forEach((s, k) => { if (doc.community_of[s.fips ?? s] === code) out.push(k); });
  return out;
}

/** Decimals a food's figures show: the file's (spain_despensa.decimals: eggs whole, cider two); else eggs whole and
 *  kilos and litres to DIGITS. */
export const decimalsOf = (food) => food.decimals ?? (food.unit === "u" ? 0 : DIGITS);

/** A figure as the panel's sentence says it (DECISIONS A129): under ten, to one decimal ("1,5", "6"); else `approx`
 *  (web/js/approx.js, passed in with its `num`) with its word ("unos 150"). */
export function sayFigure(x, lang, approx, num) {
  if (x >= 10) return approx(x, lang);
  const r = round(x);
  return Number.isInteger(r) ? num(r, null, lang) : num(r, DIGITS, lang);
}

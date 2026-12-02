// The pairs of data/parecidos.json (pipeline/build/spain_parecidos.py), read without the DOM: their order, the
// provinces each one is compared on, and the points of its scatter.

/** The pairs as objects: {ia, ib, a, b, n, r, lo, hi, pr, plo, phi}, ia / ib indexing doc.lenses, a / b their ids. */
export function pairRows(doc) {
  const cols = doc.pairs.columns;
  return doc.pairs.rows.map((row) => {
    const o = Object.fromEntries(cols.map((c, i) => [c, row[i]]));
    return { ...o, ia: o.a, ib: o.b, a: doc.lenses[o.a].id, b: doc.lenses[o.b].id };
  });
}

/** The pairs in the order asked: "r" (|r| high to low, the file's own) or "change" (|r − partial| high to low, so a
 *  likeness that fades, one that flips sign and one that grows at equal density all rank by how far they move). */
export function ordered(doc, order = "r") {
  const rows = pairRows(doc);
  const key = order === "change" ? (p) => Math.abs(p.r - p.pr) : (p) => Math.abs(p.r);
  return rows.map((p, i) => ({ p, i })).sort((x, y) => key(y.p) - key(x.p) || x.i - y.i).map((x) => x.p);
}

const Z95 = 1.959964;

/** The 95 % interval of a correlation r over n provinces from Fisher's z (the builder's `interval`). */
export function fisher(r, n, controls = 0) {
  const z = Math.atanh(r), se = 1 / Math.sqrt(n - 3 - controls);
  return [Math.tanh(z - Z95 * se), Math.tanh(z + Z95 * se)];
}

/** Whether a 95 % interval holds zero. */
export const crossesZero = (lo, hi) => lo <= 0 && hi >= 0;

/** The province indexes (into doc.provinces) a pair is compared on: a value in both lenses and in the control, Ceuta
 *  and Melilla left out. */
export function sample(doc, pair) {
  const A = doc.lenses[pair.ia].values, B = doc.lenses[pair.ib].values, Z = doc.control.values;
  const out = [];
  doc.provinces.forEach((fips, i) => {
    if (doc.excluded_provinces?.[fips] != null) return;
    if (A[i] == null || B[i] == null || Z[i] == null) return;
    out.push(i);
  });
  return out;
}

/** The scatter's points: {i, fips, x, y, density}, with the lenses' figures ("values") or what each province has over
 *  its density's line ("resid", in log10 units for a lens compared in log). */
export function points(doc, pair, mode = "values") {
  const key = mode === "resid" ? "resid" : "values";
  const A = doc.lenses[pair.ia][key], B = doc.lenses[pair.ib][key];
  return sample(doc, pair)
    .filter((i) => A[i] != null && B[i] != null)
    .map((i) => ({ i, fips: doc.provinces[i], x: A[i], y: B[i], density: doc.control.values[i] }));
}
